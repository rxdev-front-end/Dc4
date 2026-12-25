"""/painel-admin"""
import asyncio, io, re
from collections import Counter
from datetime import datetime, timedelta
import discord
from base import *
from core import *
from ui import *
from layout import card
from vip import status_embed, public_embed, publish
from icons import ico
import keyview
from setup_panel import editor, color

RISKY = ("administrator", "manage_guild", "manage_roles", "manage_channels", "ban_members", "kick_members",
         "manage_webhooks", "manage_messages", "mention_everyone", "moderate_members")
DELIVERY = {"eu": "Minha DM", "outro": "DM de outro usuário", "aqui": "Só para mim (aqui)", "logs": "Canal de logs"}

def home(i):
    v = Panel(True)
    v.btn("Keys", go(keys_menu), "primary", emoji=ico("key"), row=0)
    v.btn("Usuários VIP", go(users_menu), "primary", emoji=ico("users"), row=0)
    v.btn("Estatísticas", go(stats), emoji=ico("chart"), row=1)
    v.btn("Mensagens", go(msg_menu), emoji=ico("mega"), row=1)
    v.btn("Embed de Consulta", go(consult_menu), emoji=ico("search"), row=1)
    e = embed("Painel Administrativo", "Escolha uma área.")
    campo(e, "Keys", "Criar, listar, revogar e exportar.")
    campo(e, "Usuários VIP", "Status, tempo e histórico.")
    campo(e, "Consulta pública", "Publique a central de consulta para todos.")
    return e, v.nav()

def consult_menu(i):
    gid = i.guild.id
    v = Panel(True)
    editor(v, "Título", "consult_title", consult_menu, repost="consult", row=0, max_length=256)
    editor(v, "Descrição", "consult_desc", consult_menu, repost="consult", row=0, max_length=2000, style=discord.TextStyle.paragraph)
    editor(v, "Cor", "consult_color", consult_menu, color, repost="consult", row=0, max_length=7)
    async def send(i, item):
        cid = item.values[0].id
        await i.response.defer()
        setcfg(gid, "consult_channel", cid)
        try: note = await publish(i.guild, "consult", recreate=True)
        except discord.Forbidden: note = "Sem permissão para escrever nesse canal."
        await log(i.guild, "config", "Central de consulta publicada", i.user, f"<#{cid}>")
        await show(i, consult_menu, note)
    v.sel(discord.ui.ChannelSelect, send, "Publicar em qual canal?", channel_types=[discord.ChannelType.text], row=1)
    head = embed("Embed de Consulta", "Edite e escolha o canal. A prévia está abaixo.", "config")
    return [head, public_embed(gid, "consult")], v.nav(home)

# ---------- keys ----------
def keys_menu(i):
    v = Panel(True)
    v.btn("Criar Key", go(pick_type), "success", row=0)
    v.btn("Listar", go(key_list("todas")), row=0)
    v.btn("Consultar", code_action("Consultar Key", show_key), row=0)
    v.btn("Revogar", code_action("Revogar Key", ask_revoke), "danger", row=1)
    v.btn("Deletar", code_action("Deletar Key", ask_delete), "danger", row=1)
    v.btn("Resgatar Manualmente", go(manual), row=1)
    v.btn("Exportar", export, row=1)
    return embed("Gerenciar Keys", "Crie, consulte, revogue e exporte."), v.nav(home)

def code_action(title, then):
    async def cb(i):
        async def submit(i, code):
            k = one("SELECT * FROM keys WHERE guild_id=? AND code=?", i.guild.id, clean_code(code))
            if not k: raise ValueError("Key não encontrada.")
            await show(i, then(k["code"]))
        await ask(i, title, [("Código completo da key", "", {"max_length": 100})], submit)
    return cb

def pick_type(i):
    v = Panel(True)
    v.btn("Cargo VIP", go(pick_target("cargo")), "primary")
    v.btn("Call Privada", go(pick_target("call")), "primary")
    return embed("Criar Key", "**Passo 1/3:** tipo de recompensa."), v.nav(keys_menu)

def new_draft(gid, kind, target):
    return {"type": kind, "target": target, "duration": int(cfg(gid, "call_duration")) or None if kind == "call" else 30 * 86400,
            "validity": None, "uses": 1, "qty": 1, "note": "", "delivery": "aqui", "to": None}

def pick_target(kind):
    def screen(i):
        v = Panel(True)
        async def sel(i, item):
            val = item.values[0]
            if kind == "cargo":
                role = i.guild.get_role(val.id)
                if role.is_default() or role.managed or role >= i.guild.me.top_role:
                    raise ValueError("Cargo não atribuível: precisa ser comum e ficar abaixo do cargo do bot.")
                if any(getattr(role.permissions, p) for p in RISKY):
                    raise ValueError("Cargo com permissões de moderação/administração não pode ser entregue por key.")
                if role.id == cfg_id(i.guild.id, "admin_role"):
                    raise ValueError("O cargo admin do bot não pode ser entregue por key.")
            await show(i, draft(new_draft(i.guild.id, kind, val.id)))
        if kind == "cargo":
            v.sel(discord.ui.RoleSelect, sel, "Escolha o cargo")
        else:
            v.sel(discord.ui.ChannelSelect, sel, "Escolha a categoria", channel_types=[discord.ChannelType.category])
            v.btn("Usar categoria padrão", go(draft(new_draft(i.guild.id, kind, 0))))
        return embed("Criar Key", "**Passo 2/3:** destino da recompensa."), v.nav(pick_type)
    return screen

def short(s, none):
    if s is None: return none
    return f"{s // 3600}h" if s % 3600 == 0 else f"{s // 60}min"

def draft(d):
    def screen(i):
        v = Panel(True)
        target = f"<@&{d['target']}>" if d["type"] == "cargo" else (f"<#{d['target']}>" if d["target"] else "categoria padrão")
        e = embed("Criar Key", "Passo 3 de 3: revise e gere.")
        campo(e, "Recompensa", f"{tipo(d['type'])}\n{target}")
        campo(e, "Duração do VIP", f"{dur(d['duration'])}\nComeça a contar só no resgate.")
        campo(e, "Prazo para resgatar", dur(d["validity"]) if d["validity"] else "sem prazo")
        campo(e, "Usos por key", d["uses"] or "ilimitado", True)
        campo(e, "Quantidade", d["qty"], True)
        campo(e, "Nota interna", d["note"])
        campo(e, "Entrega", DELIVERY[d["delivery"]] + (f"\n<@{d['to']}>" if d["to"] else ""))

        async def options(i):
            async def submit(i, duration, validity, uses, qty, note):
                d.update(dict(duration=parse_dur(duration), validity=parse_dur(validity),
                              uses=0 if uses.lower() == "ilimitado" else inteiro(uses, 1, 100000, "Usos"),
                              qty=inteiro(qty, 1, 100, "Quantidade"), note=note))
                await show(i, screen)
            await ask(i, "Opções da key", [
                ("Duração do VIP (7d, 1mes, permanente)", short(d["duration"], "permanente"), {}),
                ("Prazo para resgatar (ou 'nunca')", short(d["validity"], "nunca"), {}),
                ("Usos (número ou 'ilimitado')", d["uses"] or "ilimitado", {}),
                ("Quantidade de keys (1-100)", d["qty"], {}),
                ("Nota interna", d["note"], {"required": False, "max_length": 200})], submit, view=v)

        async def delivery(i, item):
            d.update(delivery=item.values[0], to=None)
            await show(i, screen)
        v.sel(discord.ui.Select, delivery, "Forma de entrega", row=0,
              options=[discord.SelectOption(label=t, value=k, default=k == d["delivery"]) for k, t in DELIVERY.items()])
        if d["delivery"] == "outro":
            async def who(i, item):
                if item.values[0].bot: raise ValueError("Bots não recebem keys.")
                d["to"] = item.values[0].id
                await show(i, screen)
            v.sel(discord.ui.UserSelect, who, "Quem recebe", row=1)
        v.btn("Alterar opções", options, "primary", row=2)
        v.btn("Gerar", lambda i: generate(i, d, v), "success", emoji=ico("key"), row=2, disabled=d["delivery"] == "outro" and not d["to"])
        return e, v.nav(pick_type)
    return screen

async def generate(i, d, view):
    g, gid = i.guild, i.guild.id
    if view.is_finished(): return
    if d["type"] == "cargo":
        role = g.get_role(d["target"])
        if not role or role >= g.me.top_role: raise ValueError("O cargo do bot precisa estar acima do cargo VIP.")
    elif not g.get_channel(d["target"] or cfg_id(gid, "category")):
        raise ValueError("Defina a categoria das calls no /setup antes de gerar.")
    if cooldown(("criar", gid, i.user.id), 5): raise ValueError("Aguarde alguns segundos.")
    view.stop()
    await i.response.defer()
    fmt, t, codes = cfg(gid, "key_format"), now(), []
    while len(codes) < d["qty"]:
        code = new_code(fmt)
        if one("SELECT 1 FROM used WHERE guild_id=? AND code=?", gid, code): continue
        cur = run("INSERT OR IGNORE INTO keys(guild_id,code,type,target_id,duration,expires_at,max_uses,note,created_by,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                  gid, code, d["type"], d["target"], d["duration"], t + d["validity"] if d["validity"] else None, d["uses"], d["note"], i.user.id, t)
        if cur.rowcount: codes.append(code)
    setcfg(gid, "created_total", int(cfg(gid, "created_total")) + len(codes))
    info = [("Recompensa", tipo(d["type"])), ("Duração do VIP", f"{dur(d['duration'])} (conta a partir do resgate)"),
            ("Prazo para resgatar", dur(d["validity"]) if d["validity"] else "sem prazo"), ("Onde resgatar", g.name)]
    how, notice, sent = d["delivery"], "", False
    owner = d["to"] if how == "outro" else i.user.id
    msgs = keyview.messages(gid, owner, i.user.id, codes, "Sua key" if len(codes) == 1 else f"{len(codes)} keys", info)
    async def deliver(dest):
        try:
            for kw in msgs: await dest.send(**kw)
            return True
        except discord.HTTPException:
            return False
    if how in ("eu", "outro"):
        target = i.user if how == "eu" else await get_member(g, d["to"])
        sent = bool(target) and await deliver(target)
        notice = f"Enviado para {target.mention}." if sent else "DM fechada. Keys entregues aqui."
    elif how == "logs":
        ch = g.get_channel(cfg_id(gid, "log_channel"))
        if ch and not ch.permissions_for(g.default_role).view_channel: sent = await deliver(ch)
        notice = f"Enviado para {ch.mention}." if sent else "Canal de logs indisponível ou público. Keys entregues aqui."
    if not sent:
        for kw in msgs: await i.followup.send(ephemeral=True, **kw)
        notice = notice or "Keys geradas. Elas estão logo abaixo."
    await log(g, "criar", "Keys criadas", i.user, f"{len(codes)}x {tipo(d['type'])} • duração {dur(d['duration'])} • validade "
              f"{dur(d['validity']) if d['validity'] else 'nunca'} • usos {d['uses'] or '∞'} • entrega: {DELIVERY[how]}\n"
              + " ".join(f"`{mask(c)}`" for c in codes[:30]))
    await show(i, keys_menu, notice)

def redeemers(gid, code):
    r = rows("SELECT user_id, at FROM used WHERE guild_id=? AND code=? AND at>0 ORDER BY at DESC", gid, code)
    return ", ".join(f"<@{x['user_id']}> ({data(x['at'])})" for x in r[:5]) + (f" +{len(r) - 5}" if len(r) > 5 else "") or "ninguém"

def key_text(k, gid, full=False):
    left = "ilimitado" if not k["max_uses"] else max(0, k["max_uses"] - k["uses"])
    parts = [("Recompensa", tipo(k["type"])), ("Status", key_status(k)), ("Usos restantes", left),
             ("Criada em", data(k["created_at"])), ("Prazo para resgatar", data(k["expires_at"]) if k["expires_at"] else "sem prazo"),
             ("Resgatada por", redeemers(gid, k["code"])), ("Nota", k["note"] or "—")]
    if full:
        parts[1:1] = [("Duração do VIP", dur(k["duration"])), ("Criada por", f"<@{k['created_by']}>"), ("Usos feitos", k["uses"])]
    return "\n".join(f"**{a}:** {b}" for a, b in parts)

def key_list(flt):
    def screen(i):
        gid = i.guild.id
        fetch = lambda: [k for k in rows("SELECT * FROM keys WHERE guild_id=? ORDER BY id DESC", gid) if flt == "todas" or key_status(k) == flt]
        def extra(v):
            async def pick(i, item): await show(i, key_list(item.values[0]))
            v.sel(discord.ui.Select, pick, "Filtrar", row=1, options=[
                discord.SelectOption(label=f"Filtro: {f}", value=f, default=f == flt)
                for f in ("todas", "ativa", "expirada", "revogada", "esgotada")])
        return paged("Keys", fetch, lambda k: (mask(k["code"]), key_text(k, gid)), keys_menu, extra=extra, per=3)(i)
    return screen

def show_key(code):
    def screen(i):
        k = one("SELECT * FROM keys WHERE guild_id=? AND code=?", i.guild.id, code)
        v = Panel(True)
        if not k: return embed("Key", "Não existe mais.", "erro"), v.nav(keys_menu)
        v.btn("Revogar", go(ask_revoke(code)), "danger", disabled=bool(k["revoked"]))
        v.btn("Deletar", go(ask_delete(code)), "danger")
        return embed("Detalhes da key", f"||`{code}`||\n\n" + key_text(k, i.guild.id, True)), v.nav(keys_menu)
    return screen

def ask_revoke(code):
    async def yes(i):
        n = await revogar_key(i.guild, code, i.user)
        await show(i, keys_menu, f"`{mask(code)}` revogada. Benefícios removidos: {n}.")
    return confirm(f"Revogar `{mask(code)}`? Quem resgatou perde o VIP agora.", yes, keys_menu)

def ask_delete(code):
    async def yes(i):
        run("DELETE FROM keys WHERE guild_id=? AND code=?", i.guild.id, code)
        await log(i.guild, "revogar", "Key deletada", i.user, f"`{mask(code)}`")
        await show(i, keys_menu, "Key deletada.")
    return confirm(f"Deletar `{mask(code)}`? Benefícios já ativos **continuam** (para removê-los, use Revogar).", yes, keys_menu)

def manual(i):
    v = Panel(True)
    async def sel(i, item):
        uid = item.values[0].id
        async def submit(i, code):
            await i.response.defer()
            m = await get_member(i.guild, uid)
            if not m or m.bot: raise ValueError("Escolha um membro do servidor (não bot).")
            ok, msg = await redeem(i.guild, m, code, manual_by=i.user)
            await show(i, keys_menu, ("" if ok else "") + msg[:1900])
        await ask(i, "Resgatar em nome do usuário", [("Key", "", {"max_length": 100})], submit, view=v)
    v.sel(discord.ui.UserSelect, sel, "Escolha o usuário")
    return embed("Resgate manual", "Selecione quem vai receber."), v.nav(keys_menu)

async def export(i):
    ks = [k for k in rows("SELECT * FROM keys WHERE guild_id=? ORDER BY id DESC", i.guild.id) if key_status(k) == "ativa"]
    if not ks: raise ValueError("Não há keys ativas.")
    await i.response.defer(ephemeral=True, thinking=True)
    msgs = keyview.messages(i.guild.id, i.user.id, i.user.id, [k["code"] for k in ks], "Keys ativas", [("Total", len(ks))])
    for kw in msgs: await i.followup.send(ephemeral=True, **kw)
    await log(i.guild, "admin", "Keys exportadas", i.user, f"Total: {len(ks)}")

# ---------- usuários ----------
def users_menu(i):
    gid = i.guild.id
    v = Panel(True)
    fmt = lambda b: (tipo(b["type"]),
                     f"**Usuário:** <@{b['user_id']}>\n**Status:** {b['status']}\n**Ativado:** {data(b['started_at'])}\n**Expira:** {data(b['expires_at'])}" +
                     (f"\n**Restante:** {resta(b)}" if b["status"] == "ativo" else ""))
    v.btn("Status de Todos", go(paged("VIPs ativos", lambda: rows("SELECT * FROM benefits WHERE guild_id=? AND status='ativo' ORDER BY expires_at", gid), fmt, users_menu)), row=0)
    v.btn("Histórico", go(paged("Histórico", lambda: rows("SELECT * FROM benefits WHERE guild_id=? ORDER BY id DESC", gid), fmt, users_menu)), row=0)
    for label, emoji, action in (("Consultar", "", None), ("Adicionar Tempo", "", 1), ("Remover Tempo", "", -1), ("Revogar VIP", "", 0)):
        v.btn(label, go(pick_user(action)), emoji=emoji, row=1)
    async def extend_all(i):
        async def submit(i, text):
            secs = parse_dur(text, permanent=())
            async def yes(i):
                n = run("UPDATE benefits SET expires_at=expires_at+?, warned=0 WHERE guild_id=? AND status='ativo' AND expires_at IS NOT NULL", secs, gid).rowcount
                await log(i.guild, "admin", "Tempo adicionado a todos", i.user, f"Tempo: {dur(secs)}\nVIPs: {n}")
                await show(i, users_menu, f"{dur(secs)} adicionados a {n} VIPs.")
            await show(i, confirm(f"Adicionar {dur(secs)} a todos os VIPs temporários?", yes, users_menu))
        await ask(i, "Tempo para todos", [("Quanto? (ex.: 12h, 3d)", "", {})], submit, view=v)
    v.btn("Tempo para todos", extend_all, row=2)
    return embed("Usuários VIP", "Gerencie os benefícios ativos."), v.nav(home)

def pick_user(action):
    def screen(i):
        v = Panel(True)
        async def sel(i, item): await show(i, user_screen(item.values[0].id))
        v.sel(discord.ui.UserSelect, sel, "Escolha o usuário")
        hint = {None: "consultar", 1: "adicionar tempo", -1: "remover tempo", 0: "revogar"}[action]
        return embed("Escolher usuário", f"Selecione para {hint}."), v.nav(users_menu)
    return screen

def user_screen(uid):
    def screen(i):
        b = active(i.guild.id, uid)
        hist = rows("SELECT * FROM benefits WHERE guild_id=? AND user_id=? ORDER BY id DESC LIMIT 8", i.guild.id, uid)
        e = status_embed(i.guild, uid, b, "Usuário VIP")
        if b: e.add_field(name="Key usada", value=f"`{mask(b['code'])}`", inline=False)
        e.add_field(name="Já teve VIP" if hist else "Histórico", inline=False, value="\n".join(
            f"{data(h['started_at'])} • {tipo(h['type'])} • `{mask(h['code'])}` • {h['status']}" for h in hist)[:1024] or "Nunca teve VIP.")
        v = Panel(True)
        def change(sign):
            async def cb(i):
                async def submit(i, text):
                    secs = parse_dur(text, permanent=())
                    cur = active(i.guild.id, uid)
                    if not cur or not cur["expires_at"]: raise ValueError("Sem VIP ativo ou o VIP é permanente.")
                    new = cur["expires_at"] + sign * secs
                    if new <= now(): raise ValueError("Isso zera o VIP. Use Revogar.")
                    run("UPDATE benefits SET expires_at=?, warned=0 WHERE id=?", new, cur["id"])
                    await log(i.guild, "admin", "Tempo adicionado" if sign > 0 else "Tempo removido", i.user, f"<@{uid}> • {dur(secs)} • novo fim {data(new)}")
                    await show(i, screen, "Tempo atualizado.")
                await ask(i, "Ajustar tempo", [("Quanto? (ex.: 12h, 3d, 1sem)", "", {})], submit, view=v)
            return cb
        async def revoke(i):
            async def yes(i):
                cur = active(i.guild.id, uid)
                if cur: await encerrar(i.guild, cur["id"], "revogado", i.user, "Revogado pelo painel")
                await show(i, screen, "VIP revogado.")
            await show(i, confirm(f"Revogar o VIP de <@{uid}> agora?", yes, screen))
        off = not b or not b["expires_at"]
        v.btn("Adicionar tempo", change(1), "success", disabled=off)
        v.btn("Remover tempo", change(-1), disabled=off)
        v.btn("Revogar VIP", revoke, "danger", disabled=not b)
        return e, v.nav(users_menu)
    return screen

# ---------- estatísticas ----------
def stats(i):
    gid = i.guild.id
    ks = rows("SELECT * FROM keys WHERE guild_id=?", gid)
    c = Counter(key_status(k) for k in ks)
    act = Counter(r["type"] for r in rows("SELECT type FROM benefits WHERE guild_id=? AND status='ativo'", gid))
    e = embed("Estatísticas")
    campo(e, "Keys", f"Criadas: {cfg(gid, 'created_total')}\nAtivas: {c['ativa']}\nResgatadas: {sum(1 for k in ks if k['uses'])}\n"
                     f"Expiradas: {c['expirada']}\nRevogadas: {c['revogada']}\nEsgotadas: {c['esgotada']}")
    campo(e, "VIPs ativos", f"Total: {sum(act.values())}\nCargos: {act['cargo']}\nCalls: {act['call']}")

    top = rows("SELECT user_id, COUNT(*) n FROM used WHERE guild_id=? AND at>0 GROUP BY user_id ORDER BY n DESC LIMIT 5", gid)
    campo(e, "Top 5", "\n".join(f"{n}. <@{r['user_id']}> — {r['n']}" for n, r in enumerate(top, 1)) or "—")
    today = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    days = []
    for n in range(6, -1, -1):
        start = today - timedelta(days=n)
        q = one("SELECT COUNT(*) n FROM used WHERE guild_id=? AND at>=? AND at<?", gid, int(start.timestamp()), int((start + timedelta(days=1)).timestamp()))
        days.append((start.strftime("%d/%m"), q["n"]))
    top_n = max(1, max(n for _, n in days))
    campo(e, "Resgates nos últimos 7 dias", "\n".join(f"`{d}` {'█' * round(n / top_n * 10)} {n}" for d, n in days))
    v = Panel(True)
    v.btn("Atualizar", go(stats))
    return e, v.nav(home)

# ---------- mensagens ----------
def msg_menu(i):
    v = Panel(True)
    async def broadcast(i):
        async def submit(i, text):
            async def yes(i):
                if cooldown(("aviso", i.guild.id), 300): raise ValueError("Aguarde 5 minutos entre avisos em massa.")
                await show(i, msg_menu, "Enviando...")
                ok = bad = 0
                for b in rows("SELECT user_id FROM benefits WHERE guild_id=? AND status='ativo'", i.guild.id):
                    m = await get_member(i.guild, b["user_id"])
                    if m and await dm(m, view=card(embed(f"Aviso de {i.guild.name}", text, "vip"))): ok += 1
                    else: bad += 1
                    await asyncio.sleep(1)
                await log(i.guild, "admin", "Aviso aos VIPs", i.user, f"Entregues: {ok} • falhas: {bad}\n{text[:1000]}")
                try: await i.followup.send(f"Entregues: {ok} • falhas: {bad}", ephemeral=True)
                except discord.HTTPException: pass  # envio passou de 15 min
            await show(i, confirm(f"Enviar para todos os VIPs:\n\n{text}", yes, msg_menu))
        await ask(i, "Aviso para VIPs", [("Mensagem", "", {"style": discord.TextStyle.paragraph, "max_length": 1500})], submit, view=v)
    v.btn("Aviso para VIPs", broadcast, "primary")
    v.btn("Anunciar no Canal", go(announce))
    return embed("Enviar Mensagem", "Comunique-se com seus membros."), v.nav(home)

def announce(i):
    v = Panel(True)
    async def sel(i, item):
        cid = item.values[0].id
        async def submit(i, title, text, color, image):
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", color): raise ValueError("Cor no formato #RRGGBB.")
            e = embed(title, text, int(color[1:], 16))
            if image:
                if not re.fullmatch(r"https?://\S+", image): raise ValueError("URL inválida.")
                e.set_image(url=image)
            ch = i.guild.get_channel(cid)
            perms = ch.permissions_for(i.user)
            if not (perms.view_channel and perms.send_messages): raise ValueError("Você não pode escrever nesse canal.")
            await i.response.defer()
            await ch.send(view=card(e))
            await log(i.guild, "admin", "Anúncio enviado", i.user, f"{ch.mention}: {title}")
            await show(i, msg_menu, "Anúncio enviado.")
        await ask(i, "Anúncio", [("Título", "", {"max_length": 200}), ("Texto", "", {"style": discord.TextStyle.paragraph, "max_length": 3000}),
                  ("Cor", "#F1C40F", {}), ("Imagem (URL)", "", {"required": False, "max_length": 500})], submit, view=v)
    v.sel(discord.ui.ChannelSelect, sel, "Canal do anúncio", channel_types=[discord.ChannelType.text, discord.ChannelType.news])
    return embed("Anunciar", "Escolha o canal."), v.nav(msg_menu)

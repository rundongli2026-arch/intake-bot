import html, sys, yaml
ROOT, OUT = sys.argv[1], sys.argv[2]
S = yaml.safe_load(open(f"{ROOT}/config/field_schema.yaml", encoding="utf-8"))
F = {f["id"]: f for f in S["fields"]}
E = html.escape

ZH = {"company_name":"公司名","formation_state":"成立州","formation_date":"成立日期（或目标日期）","principal_office":"主办公地址",
"registered_agent":"注册代理人","alternate_names":"备选名","business_purpose":"业务目的","industry":"行业","regulatory_issues":"监管 / 牌照",
"primary_contact":"联系人","contact_email":"邮箱","contact_phone":"电话","company_address":"公司地址","website":"网站","referral":"转介来源",
"filed_documents":"已提交的文件","management_structure":"管理结构","authorized_signers":"officer / 签字与银行权限人","day_to_day_control":"日常控制人",
"member_managers":"有权代表的成员 + 权限限制","managers":"经理名单 + 是否成员 + 限制","board_members":"董事 + 投票 / 观察员",
"other_structure_details":"其他结构说明","approval_required":"需特别批准?","approval_details":"事项和门槛",
"members":"成员名单（姓名 · 地址 · 邮箱 · 个人或实体）","ownership":"持股比例","contributions":"出资方式与金额","outside_investment":"外部融资计划",
"promised_equity":"已向他人承诺股权","loans":"借款","ip_origin":"IP 来源","founder_agreements":"创始人既有协议",
"pro_rata_distributions":"按比例分配?","distribution_details":"具体安排","capital_calls":"追加出资?","capital_call_details":"时间 · 金额 · 违约后果",
"compensation":"报酬 / 报销?","compensation_details":"具体安排","transfer_restrictions":"限制转让?","transfer_details":"同意权 · 优先购买权",
"exit_events":"退出 / 身故","vesting":"vesting","buy_sell_rights":"买卖 / 拖售 / 随售?","buy_sell_details":"具体条款","fiduciary_duties":"信义义务",
"confidentiality_ip":"保密 / 竞业 / IP 预期","tax_classification":"税务分类","partnership_representative":"partnership representative",
"fiscal_year":"财年 / 会计方法","ein_needed":"需要 EIN?","ein_responsible_party":"负责人（不收 SSN）","cpa_consulted":"咨询过 CPA?","cpa_details":"顾问和意见",
"other_parties":"其他相关方?","other_parties_list":"名单和角色","disputes":"纠纷 / 政府调查","adverse_parties":"潜在对立方","background_documents":"已有文件清单","open_items":"其他未决事项"}
EN = {"company_name":"LLC name","formation_state":"State","formation_date":"Formation / target date","principal_office":"Principal office",
"registered_agent":"Registered agent","alternate_names":"Alternate names","business_purpose":"Purpose","industry":"Industry","regulatory_issues":"Regulatory / licensing",
"primary_contact":"Contact","contact_email":"Email","contact_phone":"Phone","company_address":"Company address","website":"Website","referral":"Referral",
"filed_documents":"Documents filed","management_structure":"Management structure","authorized_signers":"Officers / signing & bank authority","day_to_day_control":"Day-to-day control",
"member_managers":"Managing members + limits","managers":"Managers + member? + limits","board_members":"Board + voting / observer",
"other_structure_details":"Other structure","approval_required":"Approval needed?","approval_details":"Matters & thresholds",
"members":"Members (name · address · email · individual/entity)","ownership":"Ownership %","contributions":"Contributions","outside_investment":"Outside investment",
"promised_equity":"Equity promised to others","loans":"Loans","ip_origin":"IP origin","founder_agreements":"Founder agreements",
"pro_rata_distributions":"Pro rata?","distribution_details":"Arrangement","capital_calls":"Capital calls?","capital_call_details":"Timing · amount · default",
"compensation":"Compensation?","compensation_details":"Arrangement","transfer_restrictions":"Transfer limits?","transfer_details":"Consent · ROFR",
"exit_events":"Exit / death","vesting":"Vesting","buy_sell_rights":"Buy-sell / drag / tag?","buy_sell_details":"Terms","fiduciary_duties":"Fiduciary duties",
"confidentiality_ip":"Confidentiality / non-compete / IP","tax_classification":"Tax classification","partnership_representative":"Partnership representative",
"fiscal_year":"Fiscal year / accounting","ein_needed":"EIN needed?","ein_responsible_party":"Responsible party (no SSN)","cpa_consulted":"CPA consulted?","cpa_details":"Advisor & advice",
"other_parties":"Other parties?","other_parties_list":"Names & roles","disputes":"Disputes / inquiries","adverse_parties":"Adverse parties","background_documents":"Existing documents","open_items":"Other open items"}

LANG = sys.argv[3]
def b(zh, en, tag="span", cls=""):
    t = zh if LANG == "zh" else en
    return f'<{tag} class="{cls}">{t}</{tag}>' if (tag != "span" or cls) else t

def chip(fid):
    f = F[fid]; t = f["tier"]
    m = ' <i class="m" title="Molly">✉</i>' if f.get("origin") == "molly" else ""
    src = ", ".join(f["source"]) if isinstance(f.get("source"), list) else (f.get("source") or "")
    tip = f' title="{fid}' + (f" · {src}" if src else "") + '"'
    return f'<span class="c {t}"{tip}>{b(ZH[fid], EN[fid])}{m}</span>'

def cond_row(lead_zh, lead_en, *chips, tail=""):
    return f'<div class="row"><span class="lead">{b(lead_zh, lead_en)}</span><span class="ar">→</span>{" ".join(chips)}{tail}</div>'

def card(num, zh, en, body, note=None):
    n = f'<div class="note">{b(*note)}</div>' if note else ""
    return f'<div class="card"><h3>{num} {b(zh, en)}</h3>{body}{n}</div>'

def chips(*ids):
    return f'<div class="row">{" ".join(chip(i) for i in ids)}</div>'

s1 = chips("company_name","formation_state","formation_date","principal_office","registered_agent","alternate_names","business_purpose") + \
     chips("industry","regulatory_issues","primary_contact","contact_email","contact_phone","company_address","website","referral") + \
     cond_row("已成立", "Already formed", chip("filed_documents"))
s2 = chips("management_structure","authorized_signers","day_to_day_control") + \
     cond_row("member", "member", chip("member_managers")) + cond_row("manager", "manager", chip("managers")) + \
     cond_row("board", "board", chip("board_members")) + cond_row("other", "other", chip("other_structure_details")) + \
     f'<div class="row">{chip("approval_required")}<span class="lead">{b("是","yes")}</span><span class="ar">→</span>{chip("approval_details")}</div>'
s3 = chips("members","ownership","contributions","outside_investment") + chips("promised_equity","loans","ip_origin","founder_agreements")
s6 = chips("tax_classification","partnership_representative","fiscal_year") + \
     f'<div class="row">{chip("ein_needed")}<span class="lead">{b("是","yes")}</span><span class="ar">→</span>{chip("ein_responsible_party")}</div>' + \
     f'<div class="row">{chip("cpa_consulted")}<span class="lead">{b("是","yes")}</span><span class="ar">→</span>{chip("cpa_details")}</div>'
s4 = f'<div class="row">{chip("pro_rata_distributions")}<span class="lead">{b("否","no")}</span><span class="ar">→</span>{chip("distribution_details")}</div>' + \
     f'<div class="row">{chip("capital_calls")}<span class="lead">{b("是","yes")}</span><span class="ar">→</span>{chip("capital_call_details")}</div>' + \
     f'<div class="row">{chip("compensation")}<span class="lead">{b("是","yes")}</span><span class="ar">→</span>{chip("compensation_details")}</div>'
s5 = f'<div class="row">{chip("transfer_restrictions")}<span class="lead">{b("是","yes")}</span><span class="ar">→</span>{chip("transfer_details")}</div>' + \
     f'<div class="row">{chip("buy_sell_rights")}<span class="lead">{b("是","yes")}</span><span class="ar">→</span>{chip("buy_sell_details")}</div>' + \
     chips("exit_events","vesting","fiduciary_duties","confidentiality_ip")
s7 = f'<div class="row">{chip("other_parties")}<span class="lead">{b("是","yes")}</span><span class="ar">→</span>{chip("other_parties_list")}</div>' + \
     chips("disputes","adverse_parties","background_documents")
s8 = chips("open_items")

fig1 = f"""
<div class="legend"><span class="c required">{b('必填','Required')}</span>{b('追问到具体值；客户明确未定则标记交律师；最多问 2 次','Followed up until specific; "leave it" → attorney; max 2 asks')}
<span class="c conditional">{b('条件必填','Conditional')}</span>{b('箭头左边的条件满足后才问，问了就必填','Asked only when the condition on the left holds, then required')}
<span class="c once">{b('问一次','Once')}</span>{b('空白才问，可接受"待讨论"','Asked once if blank; "to be discussed" accepted')}
<span class="c once">{b('字段','Field')} <i class="m">✉</i></span>{b('来自 Molly 邮件，问卷里没有；追问时加一句 "If you already covered this in your form, just say so."','From Molly’s email, not in the form; asked with "If you already covered this in your form, just say so."')}</div>
<div class="grid">
{card(1,'公司基本信息','Company basics',s1,('实体类型固定为 LLC；客户提到 corp 时记下来交律师。','Entity type fixed to LLC; a mention of corp is noted for the attorney.'))}
{card(2,'管理结构','Management',s2)}
{card(3,'成员与出资','Members & contributions',s3,('成员人数由成员名单推断；没有比例的行、激励池、拟投资人不计。','Member count is inferred from the member list; rows without a stake, pools and proposed investors are excluded.'))}
{card(6,'税务与行政','Tax & administration',s6)}
</div>
<div class="gate"><div class="gatehead">{b('仅当成员 ≥ 2 人时才问以下两节；单成员直接跳过','Sections 4–5 only with 2+ members; single-member LLCs skip them')}</div>
<div class="grid">{card(4,'经济条款','Economics',s4)}{card(5,'经营协议条款','Operating agreement terms',s5)}</div></div>
<div class="grid">{card(7,'相关方与风险','Related parties & risks',s7)}{card(8,'收尾','Wrap-up',s8)}</div>
"""

# ---------- fig 2: chat flow ----------
def box(zh, en, cls="", sub=None):
    s = f'<div class="sub">{b(*sub)}</div>' if sub else ""
    return f'<div class="bx {cls}"><div class="t">{b(zh, en)}</div>{s}</div>'
def msg(who, text):
    return f'<div class="msg {who}">{text}</div>'

fig2 = f"""
<div class="simple">
{box('客户上传问卷','Client uploads form','start')}<div class="h">→</div>
{box('规则读问卷，填字段表','Rules read it, fill field table')}<div class="h">→</div>
{box('挑一个缺口，发固定模板问题','Pick one gap, ask with template')}<div class="h">→</div>
{box('客户回答','Client answers','start')}<div class="h">→</div>
{box('判断回复类型','Classify reply','llm',('模型只做这一步','only model step'))}<div class="h">→</div>
{box('记录；2 次仍没答 → 交律师','Record; open after 2 asks → attorney')}<div class="h">→</div>
{box('没缺口了 → 生成交接报告','No gaps → handoff report','end')}
</div>
<p class="small">{b('中间四步循环，直到字段表没有缺口。每轮只问一个字段。','The middle four steps loop until the table has no gaps. One field per turn.')}</p>
"""

# ---------- fig 3: reply handling ----------
def k(kind, ex, zh, en, cls=""):
    return f'<tr class="{cls}"><td><code>{kind}</code></td><td class="ex">{ex}</td><td>{b(zh, en)}</td></tr>'
def turn(who, text, inside_zh, inside_en):
    return f'<div class="turn"><div class="msg {who}">{text}</div><div class="inside">{b(inside_zh, inside_en)}</div></div>'
fig3 = f"""
<p class="cap">{b('以 Halcyon 样例为例：问卷里"成立州"写了 no preference，"注册代理人"空白。左边是客户看到的对话，右边是机器人内部发生的事。','Halcyon sample: the form says "no preference" for state and leaves registered agent blank. Left: what the client sees. Right: what happens inside the bot.')}</p>
<div class="turns">
{turn('bot','In the question "<b>State / Jurisdiction of Formation</b>", you wrote: “No preference — happy to follow your advice.” This part still seems open. Which state would you like to form the LLC in? If you’d rather leave it for the attorney, just say so.',
 '读问卷时在 A08 的文字里命中短语 <code>no preference</code> → 状态 undecided。它是必填，排在第一个缺口。模板：引原题 + 引触发句 + 字段表里的追问句。','Reading the form, phrase <code>no preference</code> hit in A08 → status undecided. Required, so it is the first gap. Template: form question + trigger sentence + the field’s follow-up.')}
{turn('user','Which state is better for raising money?',
 '正则没命中特殊回复 → 交模型。模型返回 kind=<code>legal_question</code>，target=none。不记录，原句进交律师清单，再问一遍原题，不消耗追问次数。','No regex hit → model. Returns kind=<code>legal_question</code>, target=none. Nothing recorded; the sentence goes to the attorney list; the question is asked again without using an attempt.')}
{turn('bot','I can’t give legal advice, but I’ve noted your question for the attorney. Which state would you like to form the LLC in? If you’d rather leave it for the attorney, just say so.','','')}
{turn('user','Let’s go with Massachusetts.',
 '模型返回 kind=<code>answered</code>，target=<code>formation_state</code>。原文保留，新答案以 [Update in chat] 追加；状态 undecided → filled；来源记为 chat:turn2。','Model returns kind=<code>answered</code>, target=<code>formation_state</code>. Form text kept, new answer appended as [Update in chat]; status undecided → filled; source chat:turn2.')}
{turn('bot','Got it — noted under <b>State of formation</b>: “Let’s go with Massachusetts.” The question "<b>Registered agent name and registered office address</b>" was left blank. Who will serve as the registered agent, and at what address? If you’d like the firm to arrange a commercial registered agent, just let me know.',
 '复述后立刻接下一个缺口：B04 空白 → missing，必填。','Echo, then straight to the next gap: B04 blank → missing, required.')}
{turn('user','decide it now',
 '正则命中"只表态没内容" → 不经过模型，不记录。回 "Sure — go ahead." 并重复问题。','Regex: agree without content → no model call, nothing recorded. Reply "Sure — go ahead." and repeat the question.')}
{turn('user','Leave it for the attorney.',
 '模型返回 kind=<code>undecided</code>。必填字段从聊天中得到"未定" → 直接标记 attorney，交律师清单加一条 "Registered agent: client chose to leave it for the attorney"。','Model returns kind=<code>undecided</code>. A required field left open in chat → marked attorney; attorney list gets "Registered agent: client chose to leave it for the attorney".')}
{turn('bot','Understood — I’ll leave <b>Registered agent</b> for the attorney. …',
 '继续到下一个缺口（Molly 的问一次题）。全部问完后 done=true，报告里：事实表、交律师 2 条、客户问题 1 条、聊天改动 1 条。','Continues to the next gap (Molly’s once questions). When all are done: done=true; the report lists the facts, 2 attorney items, 1 client question, 1 chat change.')}
</div>
"""

CSS = """
:root{--paper:#f7f5f0;--sheet:#fff;--ink:#1f1d1a;--muted:#6f6a61;--line:#e2ddd2}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.55 "IBM Plex Sans","Noto Sans SC",system-ui,sans-serif}
header{position:sticky;top:0;z-index:5;background:var(--sheet);border-bottom:1px solid var(--line)}
.bar{max-width:1180px;margin:0 auto;padding:10px 24px;display:flex;gap:18px;align-items:center;flex-wrap:wrap}
.bar h1{font-size:16px;margin:0;font-weight:600}nav{display:flex;gap:14px;font-size:14px}nav a{color:var(--muted);text-decoration:none}
.lang{margin-left:auto;display:flex;border:1px solid var(--line);border-radius:6px;overflow:hidden}.lang a{padding:4px 12px;font-size:13px;color:var(--muted);text-decoration:none}.lang a.on{background:var(--ink);color:#fff}
.simple{display:flex;align-items:center;flex-wrap:wrap;gap:6px}.simple .bx{flex:1 1 120px;min-height:64px}.h{color:var(--muted)}
.turns{max-width:1000px}.turn{display:grid;grid-template-columns:1fr 1fr;gap:16px;align-items:start;margin:4px 0}.turn .msg{margin:0}.turn .msg.user{margin-left:40px}.inside{font-size:13px;color:var(--muted);padding:4px 0}
main{max-width:1180px;margin:0 auto;padding:8px 24px 80px}section{margin-top:40px}
h2{font-size:22px;margin:0 0 4px;font-weight:600}h3{font-size:16px;margin:0 0 10px;font-weight:600}
.cap{color:var(--muted);margin:0 0 14px;max-width:900px}
.c{display:inline-block;border:1px solid #cfcabf;background:var(--sheet);border-radius:6px;padding:2px 9px;font-size:14px;margin:3px 4px 3px 0;white-space:nowrap}
.c.required{background:#d9f0c8;border-color:#8bc46e}.c.conditional{background:#d6e6fb;border-color:#7ea8e3}
.m{font-style:normal;color:var(--muted);font-size:12px;margin-left:3px}
.legend{margin:10px 0 16px;font-size:14px;color:var(--muted);line-height:2.1}.legend .c{margin-right:6px}.legend .c+span,.legend .c+.zh{margin-right:18px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:16px}
.card{background:var(--sheet);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.row{display:flex;flex-wrap:wrap;align-items:center;margin:2px 0}.lead{color:var(--muted);margin-right:6px;font-size:14px}.ar{color:var(--muted);margin-right:6px}
.note{color:var(--muted);font-size:13px;margin-top:8px}
.gate{border:1px dashed #b9b3a6;border-radius:10px;padding:12px 14px 0;margin-bottom:16px}.gatehead{color:var(--muted);font-size:14px;margin-bottom:10px}
.flow{display:grid;grid-template-columns:1fr 1.3fr 1fr;gap:18px}.lane{background:var(--sheet);border:1px solid var(--line);border-radius:10px;padding:12px}
.lanehead{font-weight:600;margin-bottom:10px;padding-bottom:6px;border-bottom:1px solid var(--line)}
.bx{border:1px solid #cfcabf;border-radius:8px;padding:8px 10px;background:#fbfaf6}.bx .t{font-weight:600;font-size:14px}.sub{color:var(--muted);font-size:12.5px}
.bx.start{background:#efece4}.bx.llm{background:#fbe3dc;border-color:#d9876f}.bx.end{background:#d9f0c8;border-color:#8bc46e}
.v{color:var(--muted);text-align:center;font-size:13px;padding:3px 0}
.msg{font-family:Georgia,"Noto Serif SC",serif;font-size:13px;border-radius:8px;padding:6px 10px;margin:6px 0}.msg.bot{background:#f1efe8}.msg.user{background:#e4ecf7;margin-left:30px}
.flow3{max-width:520px}
table{border-collapse:collapse;width:100%;font-size:13.5px;background:var(--sheet);border:1px solid var(--line);border-radius:8px;overflow:hidden;margin-top:14px}
th{text-align:left;background:#efece4;padding:7px 10px;font-weight:600}td{padding:7px 10px;border-top:1px solid var(--line);vertical-align:top}
.kinds td.ex{font-family:Georgia,"Noto Serif SC",serif}.kinds tr.rx td{background:#f4f2ec}
code,.mono{font-family:"IBM Plex Mono",monospace;font-size:12.5px}
.who{display:inline-block;font-size:12px;padding:1px 8px;border-radius:10px;white-space:nowrap}.who.eng{background:#e4ecf7;color:#2f4f6f}.who.law{background:#fbe3dc;color:#8a2b1e}
.small{font-size:13px;color:var(--muted)}

@media(max-width:860px){.grid,.flow{grid-template-columns:1fr}}
"""

page = f"""<!DOCTYPE html><html lang="{LANG}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LLC Intake Bot — Architecture</title>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono&family=IBM+Plex+Sans:wght@400;600&family=Noto+Sans+SC:wght@400;600&display=swap" rel="stylesheet">
<style>{CSS}</style></head><body>
<header><div class="bar"><h1>{b('LLC 问卷追问机器人 · 架构','LLC intake follow-up bot · Architecture')}</h1>
<nav><a href="#f1">{b('图 1 字段','Fig 1 Fields')}</a><a href="#f2">{b('图 2 流程','Fig 2 Flow')}</a><a href="#f3">{b('图 3 回复处理','Fig 3 Replies')}</a></nav>
<div class="lang"><a href="architecture-zh.html" class="{'on' if LANG=='zh' else ''}">中文</a><a href="architecture-en.html" class="{'on' if LANG=='en' else ''}">EN</a></div></div></header><main>

<section id="f1"><h2>{b('图 1 · 字段全景','Fig 1 · All fields')}</h2>
<p class="cap">{b('客户先交问卷，机器人只就这些字段里缺的、没定的追问。颜色表示级别；箭头表示左边条件满足才问右边。鼠标悬停可看字段 id 和问卷题号。','The client submits the form first; the bot only follows up on these fields when missing or open. Colour = tier; an arrow means the right side is asked only when the left side holds. Hover a chip for its id and form question number.')}</p>
{fig1}</section>

<section id="f2"><h2>{b('图 2 · 一次对话怎么走','Fig 2 · How one session runs')}</h2>
<p class="cap">{b('只有红色那一步用到模型，而且它只做分类，不写发给客户的话。','Only the red step uses the model, and it only classifies; it never writes what the client sees.')}</p>
{fig2}</section>

<section id="f3"><h2>{b('图 3 · 一条回复怎么被处理','Fig 3 · How one reply is handled')}</h2>
{fig3}</section>

</main></body></html>"""
open(OUT, "w", encoding="utf-8").write(page); print(len(page))

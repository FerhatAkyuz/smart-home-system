import pathlib

from classdiag import Cls, Diagram

D = Diagram(1792, 860)
eng = D.add(Cls("RuleEngine", 30, 20, 330, [], ["+on_event(e: DomainEvent)", "+run_now(rule_id: str)"]))
rule = D.add(
    Cls(
        "Rule",
        30,
        230,
        330,
        ["+id: str", "+name: str", "+enabled: bool", "+cooldown_seconds: int", "+actions: list<dict>"],
        ["+in_cooldown(now): bool"],
    )
)
trg = D.add(
    Cls("Trigger", 500, 20, 330, [], ["+matches(e: DomainEvent): bool*", "+topic(): str*"], "«abstract»", abstract=True)
)
et = D.add(Cls("EventTrigger", 470, 230, 180, compact=True))
tt = D.add(Cls("TimeTrigger", 670, 230, 180, compact=True))
cond = D.add(
    Cls("Condition", 500, 360, 360, [], ["+is_satisfied_by(ctx: RuleContext): bool*"], "«abstract»", abstract=True)
)
andc = D.add(Cls("AndCondition", 440, 590, 230, ["+parts: list<Condition>"], []))
pres = D.add(Cls("PresenceCondition", 690, 590, 230, ["+state: str"], []))
D.rel("aggregate", "RuleEngine", "B", "Rule", "T", a_mult="1", b_mult="0..*", mult_off=((14, 28), (14, -12)))
D.rel(
    "compose",
    "Rule",
    "R",
    "Trigger",
    "L",
    via=[(430, 280), (430, 81)],
    a_f=0.25,
    b_f=0.5,
    a_mult="1",
    b_mult="1",
    mult_off=((30, 26), (-22, -10)),
)
D.rel(
    "compose",
    "Rule",
    "R",
    "Condition",
    "L",
    via=[(455, 350), (455, 409.5)],
    a_f=0.6,
    b_f=0.5,
    a_mult="1",
    b_mult="0..1",
    mult_off=((30, -10), (-38, -10)),
)
D.tree("Trigger", ["EventTrigger", "TimeTrigger"], 200)
D.tree("Condition", ["AndCondition", "PresenceCondition"], 560)
D.rel(
    "aggregate",
    "AndCondition",
    "L",
    "Condition",
    "L",
    via=[(415, 630.5), (415, 440)],
    a_f=0.5,
    b_f=0.808,
    a_mult="1",
    b_mult="2..*",
    label="parts",
    label_at=(388, 560),
    mult_off=((-16, 28), (-50, 26)),
)
em = D.add(Cls("EnergyManager", 990, 20, 420, ["+current_mode: str"], ["+apply(key: str, actor: str): MacroCommand"]))
es = D.add(
    Cls(
        "EnergyStrategy",
        1020,
        230,
        360,
        ["+key: str"],
        ["+plan(devices, service): list<Command>*"],
        "«abstract»",
        abstract=True,
    )
)
eco = D.add(Cls("EcoStrategy", 1000, 440, 180, compact=True))
night = D.add(Cls("NightStrategy", 1200, 440, 200, compact=True))
D.rel(
    "aggregate", "EnergyManager", "B", "EnergyStrategy", "T", a_mult="1", b_mult="1..*", mult_off=((14, 28), (14, -12))
)
D.tree("EnergyStrategy", ["EcoStrategy", "NightStrategy"], 410)
cm = D.add(Cls("Command", 1500, 230, 260, compact=True, stereo="«abstract»", abstract=True))
D.rel("dep", "EnergyStrategy", "R", "Command", "L", a_f=0.24, b_f=0.535, label="«üretir»", label_at=(1440, 248))
nh = D.add(
    Cls(
        "NotificationHandler",
        1020,
        560,
        400,
        ["-_next: NotificationHandler"],
        ["+set_next(h): NotificationHandler", "+handle(n: Notification)"],
        "«abstract»",
        abstract=True,
    )
)
qh = D.add(Cls("QuietHoursFilter", 1010, 790, 220, compact=True))
ch = D.add(Cls("ChannelHandler", 1250, 790, 200, compact=True))
D.tree("NotificationHandler", ["QuietHoursFilter", "ChannelHandler"], 765)
D.rel(
    "assoc",
    "NotificationHandler",
    "R",
    "NotificationHandler",
    "R",
    via=[(1500, 597.25), (1500, 671.75)],
    a_f=0.25,
    b_f=0.75,
    a_mult="0..1",
    b_mult="0..1",
    label="_next",
    label_at=(1545, 640),
    mult_off=((12, -10), (12, 26)),
)
D.note(
    30,
    470,
    330,
    ["Interpreter: JSON kural → nesne ağacı", "Specification: koşullar and/or/not ile", "birleştirilir (Composite)"],
)
D.note(1500, 380, 270, ["Strategy: enerji modu", "çalışma anında değişir"])
D.note(1480, 770, 290, ["Chain of Responsibility:", "inbox → sessiz saat → kanal"])
open(pathlib.Path(__file__).parent.parent / "sinif-4.svg", "w", encoding="utf-8").write(D.svg())

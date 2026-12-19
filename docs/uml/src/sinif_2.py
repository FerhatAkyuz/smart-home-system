import pathlib

from classdiag import Cls, Diagram

D = Diagram(1792, 860)
ss = D.add(
    Cls(
        "SecuritySystem",
        40,
        20,
        420,
        ["-_state: SecurityState", "-_failed_attempts: int", "+exit_delay_seconds: int"],
        [
            "+mode(): SecurityMode",
            "+arm_home(pin: str)",
            "+arm_away(pin: str)",
            "+disarm(pin: str)",
            "+system_arm_away(): bool",
            "+handle_sensor(type: str, active: bool)",
            "+tick()",
        ],
    )
)
st = D.add(
    Cls(
        "SecurityState",
        640,
        20,
        430,
        ["+mode: SecurityMode", "+deadline: datetime"],
        [
            "+arm_home(ctx: SecuritySystem)",
            "+arm_away(ctx: SecuritySystem)",
            "+disarm(ctx: SecuritySystem)",
            "+on_sensor(ctx, type: str, active: bool)",
            "+on_tick(ctx: SecuritySystem)",
        ],
        "«abstract»",
        abstract=True,
    )
)
names = ["DisarmedState", "ArmingState", "ArmedHomeState", "ArmedAwayState", "PendingState", "TriggeredState"]
x = 640
for n in names:
    w = 11 * len(n) + 30
    D.add(Cls(n, x, 330, w, compact=True))
    x += w + 16
D.tree("SecurityState", names, 300)
D.rel(
    "compose",
    "SecuritySystem",
    "R",
    "SecurityState",
    "L",
    a_f=0.33,
    b_f=0.4,
    a_mult="1",
    b_mult="1",
    label="mevcut durum",
    label_at=(550, 86),
    mult_off=((30, 26), (-22, 26)),
)
user = D.add(
    Cls(
        "User",
        40,
        440,
        380,
        ["+id: str", "+name: str", "+role: Role", "+token_hash: str", "+disabled: bool"],
        ["+can(p: Permission): bool", "+issue_token(): str", "+revoke()"],
    )
)
role = D.add(Cls("Role", 560, 440, 220, ["ADMIN", "MEMBER", "GUEST"], [], "«enumeration»"))
hh = D.add(
    Cls(
        "Household",
        1220,
        415,
        545,
        [],
        ["+occupied(): bool", "+home_count(): int", "+update(user_id, home, source, at): list<DomainEvent>"],
    )
)
res = D.add(Cls("Resident", 1342, 620, 300, ["+user_id: str", "+name: str", "+home: bool", "+source: str"], []))
D.rel(
    "assoc",
    "User",
    "R",
    "Role",
    "L",
    a_f=0.2,
    b_f=0.338,
    a_mult="0..*",
    b_mult="1",
    label="role",
    label_at=(490, 482),
    mult_off=((10, 26), (-24, 26)),
)
D.rel(
    "compose",
    "Household",
    "B",
    "Resident",
    "T",
    a_f=0.5,
    b_f=0.5,
    a_mult="1",
    b_mult="0..*",
    mult_off=((12, 28), (12, -10)),
)
D.rel(
    "assoc",
    "Resident",
    "L",
    "User",
    "R",
    a_f=0.34,
    b_f=0.94,
    a_mult="0..1",
    b_mult="1",
    label="user_id",
    label_at=(880, 662),
    mult_off=((-50, -10), (12, -10)),
)
D.note(
    560,
    740,
    600,
    ["Geçiş kuralları her durumun kendi sınıfında:", "Disarmed → Arming → ArmedAway → (sensör) Pending → Triggered"],
)
open(pathlib.Path(__file__).parent.parent / "sinif-2.svg", "w", encoding="utf-8").write(D.svg())

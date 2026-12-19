import pathlib

from classdiag import Cls, Diagram

D = Diagram(1792, 860)
px = D.add(
    Cls(
        "AuthorizationProxy",
        30,
        20,
        400,
        ["-_target: SmartHomeFacade", "+user: User", "-_audit: AuditTrail"],
        ["+__getattr__(name: str): Callable", "-_check(p: Permission, op: str)"],
    )
)
au = D.add(
    Cls(
        "AuditTrail",
        30,
        330,
        400,
        [],
        ["+record(actor, role, action, params, outcome)", "+query(actor, action, outcome): list"],
    )
)
fa = D.add(
    Cls(
        "SmartHomeFacade",
        600,
        20,
        440,
        [],
        [
            "+control_device(id, attr, value, actor): dict",
            "+activate_scene(id, actor): dict",
            "+arm_security(mode, pin): dict",
            "+undo(actor): dict",
        ],
    )
)
inv = D.add(
    Cls(
        "CommandInvoker",
        1250,
        20,
        510,
        ["-_undo: dict<str, deque>", "-_redo: dict<str, list>"],
        [
            "+execute(cmd: Command, actor: str): CommandRecord",
            "+undo(actor: str): CommandRecord",
            "+redo(actor: str): CommandRecord",
        ],
    )
)
cmd = D.add(
    Cls("Command", 1310, 300, 240, [], ["+execute()*", "+undo()*", "+description(): str*"], "«abstract»", abstract=True)
)
sac = D.add(
    Cls(
        "SetAttributeCommand",
        1290,
        530,
        280,
        ["+device_id: str", "+attribute: str", "+value: Any", "-_before: dict"],
        ["+execute()", "+undo()"],
    )
)
ds = D.add(
    Cls(
        "DeviceService",
        600,
        330,
        480,
        [],
        [
            "+get(id: str): Device",
            "+set_attribute(id, attr, value, expected_version): Any",
            "+restore_state(id: str, state: dict)",
        ],
    )
)
repo = D.add(
    Cls(
        "DeviceRepository",
        600,
        560,
        300,
        [],
        ["+get(id: str): Device", "+list(): list<Device>", "+save(d: Device)"],
        "«interface»",
    )
)
sql = D.add(Cls("SQLiteDeviceRepository", 560, 740, 380, ["-_identity_map: dict<str, Device>"], ["+save(d: Device)"]))
bus = D.add(
    Cls(
        "EventBus",
        30,
        560,
        400,
        ["-_subscribers: dict<str, list>"],
        ["+subscribe(topic: str, h: Handler)", "+publish(e: DomainEvent)"],
    )
)
D.rel(
    "assoc",
    "AuthorizationProxy",
    "R",
    "SmartHomeFacade",
    "L",
    a_f=0.3,
    b_f=0.353,
    a_mult="1",
    b_mult="1",
    label="sarmalar",
    label_at=(515, 62),
    mult_off=((10, 24), (-22, 24)),
)
D.rel(
    "assoc",
    "AuthorizationProxy",
    "B",
    "AuditTrail",
    "T",
    a_mult="1",
    b_mult="0..1",
    label="kaydeder",
    label_at=(290, 300),
    mult_off=((12, 26), (12, -12)),
)
D.rel(
    "compose",
    "SmartHomeFacade",
    "R",
    "CommandInvoker",
    "L",
    a_f=0.3,
    b_f=0.254,
    a_mult="1",
    b_mult="1",
    mult_off=((30, 26), (-22, 26)),
)
D.rel(
    "compose",
    "SmartHomeFacade",
    "B",
    "DeviceService",
    "T",
    a_f=0.5,
    b_f=0.4583,
    a_mult="1",
    b_mult="1",
    mult_off=((14, 28), (14, -12)),
)
D.rel(
    "aggregate",
    "CommandInvoker",
    "B",
    "Command",
    "T",
    a_f=0.353,
    b_f=0.5,
    a_mult="1",
    b_mult="0..*",
    label="geçmiş (kullanıcı başına)",
    label_at=(1530, 262),
    mult_off=((14, 28), (14, -12)),
)
D.tree("Command", ["SetAttributeCommand"], 505)
D.rel(
    "assoc",
    "SetAttributeCommand",
    "L",
    "DeviceService",
    "R",
    via=[(1180, 610), (1180, 406)],
    a_f=0.4,
    b_f=0.6,
    a_mult="0..*",
    b_mult="1",
    mult_off=((-52, -10), (12, -10)),
)
D.rel(
    "assoc",
    "DeviceService",
    "B",
    "DeviceRepository",
    "T",
    a_f=0.3125,
    b_f=0.5,
    a_mult="1",
    b_mult="1",
    mult_off=((12, 28), (12, -12)),
)
D.tree("DeviceRepository", ["SQLiteDeviceRepository"], 718, kind="realize")
D.rel(
    "dep",
    "DeviceService",
    "L",
    "EventBus",
    "R",
    via=[(520, 406), (520, 620)],
    a_f=0.6,
    b_f=0.45,
    label="«yayınlar»",
    label_at=(610, 510),
)
open(pathlib.Path(__file__).parent.parent / "sinif-3.svg", "w", encoding="utf-8").write(D.svg())

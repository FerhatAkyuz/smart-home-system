import pathlib

from classdiag import Cls, Diagram

D = Diagram(1792, 860)
hc = D.add(
    Cls(
        "HomeComponent",
        640,
        8,
        400,
        ["+component_id: str", "+display_name: str"],
        ["+iter_devices(): Iterator<Device>*", "+total_power_watts(): float"],
        "«abstract»",
        abstract=True,
    )
)
zone = D.add(
    Cls(
        "Zone",
        40,
        250,
        400,
        ["+kind: str", "-children: list<HomeComponent>"],
        ["+add(c: HomeComponent): Zone", "+remove(c: HomeComponent)", "+find(id: str): HomeComponent"],
    )
)
dev = D.add(
    Cls(
        "Device",
        640,
        250,
        430,
        ["+TYPE: DeviceKind", "+id: str", "+name: str", "+room_id: str", "+version: int", "+online: bool"],
        [
            "+get(attr: str): Any",
            "+set_attribute(attr: str, value: Any): Any",
            "+power_consumption_watts(): float",
            "+pull_events(): list<DomainEvent>",
        ],
        "«abstract»",
        abstract=True,
    )
)
spec = D.add(
    Cls(
        "AttributeSpec",
        1310,
        250,
        360,
        ["+kind: type", "+writable: bool", "+minimum: float", "+maximum: float"],
        ["+coerce(name: str, value: Any): Any"],
        "«value object»",
    )
)
ev = D.add(
    Cls(
        "DomainEvent",
        1310,
        548,
        360,
        ["+TOPIC: str", "+event_id: str", "+occurred_at: datetime"],
        [],
        "«abstract»",
        abstract=True,
    )
)
room = D.add(Cls("Room", 40, 500, 300, ["+id: str", "+name: str", "+floor: str"], []))
y = 672
light = D.add(Cls("Light", 100, y, 345, [], ["+power_consumption_watts(): float"]))
th = D.add(Cls("Thermostat", 465, y, 310, ["+HYSTERESIS: float"], ["+update_current_temperature(t)"]))
lock = D.add(Cls("DoorLock", 795, y, 160, [], ["+lock()", "+unlock()"]))
sen = D.add(Cls("Sensor", 975, y, 310, [], ["+report(attr: str, value: Any)"], "«abstract»", abstract=True))
for c in (light, th, lock):
    c.y = y + 18
D.tree("HomeComponent", ["Zone", "Device"], 205)
D.tree("Device", ["Light", "Thermostat", "DoorLock", "Sensor"], 640)
D.rel(
    "aggregate",
    "Zone",
    "T",
    "HomeComponent",
    "L",
    via=[(140, 92)],
    a_f=0.25,
    b_f=0.4,
    a_mult="1",
    b_mult="0..*",
    label="children",
    label_at=(390, 82),
    mult_off=((-22, -14), (-50, -12)),
)
D.rel(
    "compose",
    "Device",
    "R",
    "AttributeSpec",
    "L",
    a_f=0.3,
    b_f=0.477,
    a_mult="1",
    b_mult="1..*",
    label="ATTRIBUTES",
    label_at=(1190, 328),
    mult_off=((30, 28), (-46, 28)),
)
D.rel(
    "link",
    "Room",
    "R",
    "Device",
    "L",
    via=[(590, 570), (590, 513)],
    a_f=0.55,
    b_f=0.85,
    a_mult="1",
    b_mult="0..*",
    label="içerir",
    label_at=(480, 566),
    mult_off=((10, -10), (-46, -10)),
)
D.rel(
    "dep",
    "Device",
    "R",
    "DomainEvent",
    "L",
    via=[(1190, 470), (1190, 610)],
    a_f=0.62,
    b_f=0.5,
    label="«üretir»",
    label_at=(1250, 600),
)
open(pathlib.Path(__file__).parent.parent / "sinif-1.svg", "w", encoding="utf-8").write(D.svg())

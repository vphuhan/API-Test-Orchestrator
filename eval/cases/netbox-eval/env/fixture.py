# Dữ liệu mẫu cho netbox-eval (chạy bằng manage.py nbshell). Hai tenant, mỗi tenant vài site, rack, prefix; bốn người
# dùng với token cố định: admin (superuser), alice (sửa object của tenant north), bob (sửa object của tenant south),
# viewer (chỉ đọc mọi thứ). Quyền theo object của NetBox (ObjectPermission với constraints theo tenant).
from core.models import ObjectType as ContentType
from dcim.models import Site, Rack, Manufacturer, DeviceType, DeviceRole, Device
from ipam.models import Prefix, VLAN
from tenancy.models import Tenant
from users.models import User, Token, ObjectPermission

TOK = {"admin": "a" * 40, "alice": "1" * 39 + "a", "bob": "2" * 39 + "b", "viewer": "3" * 39 + "c"}
north = Tenant.objects.create(name="North", slug="north")
south = Tenant.objects.create(name="South", slug="south")
users = {}
for name in TOK:
    u = User.objects.create_user(username=name, password=f"{name}-bench-pw", is_superuser=(name == "admin"),
                                 is_staff=(name == "admin"))
    Token.objects.create(user=u, key=TOK[name], write_enabled=True)
    users[name] = u
models = [Site, Rack, Device, Prefix, VLAN]
cts = [ContentType.objects.get_for_model(m) for m in models]
for name, tenant in (("alice", north), ("bob", south)):
    p = ObjectPermission.objects.create(name=f"{name}-own-tenant", actions=["view", "add", "change", "delete"],
                                        constraints={"tenant__slug": tenant.slug})
    p.object_types.set(cts)
    p.users.add(users[name])
v = ObjectPermission.objects.create(name="viewer-all", actions=["view"])
v.object_types.set(cts + [ContentType.objects.get_for_model(Tenant), ContentType.objects.get_for_model(DeviceRole),
                         ContentType.objects.get_for_model(DeviceType), ContentType.objects.get_for_model(Manufacturer)])
v.users.add(users["viewer"])
for u in ("alice", "bob"):   # đọc được danh mục dùng chung để tạo device
    r = ObjectPermission.objects.create(name=f"{u}-catalog-view", actions=["view"])
    r.object_types.set([ContentType.objects.get_for_model(m) for m in (Tenant, DeviceRole, DeviceType, Manufacturer)])
    r.users.add(users[u])
mf = Manufacturer.objects.create(name="Acme", slug="acme")
dt = DeviceType.objects.create(manufacturer=mf, model="Switch 48", slug="switch-48")
role = DeviceRole.objects.create(name="Access", slug="access")
for tenant, sites in ((north, ("north-hq", "north-dc")), (south, ("south-hq",))):
    for s in sites:
        site = Site.objects.create(name=s, slug=s, tenant=tenant)
        rack = Rack.objects.create(name=f"{s}-r1", site=site, tenant=tenant)
        Device.objects.create(name=f"{s}-sw1", site=site, rack=rack, device_type=dt, role=role, tenant=tenant)
    Prefix.objects.create(prefix="10.1.0.0/16" if tenant == north else "10.2.0.0/16", tenant=tenant)
    VLAN.objects.create(vid=100 if tenant == north else 200, name=f"{tenant.slug}-users", tenant=tenant)
print("fixture ok")

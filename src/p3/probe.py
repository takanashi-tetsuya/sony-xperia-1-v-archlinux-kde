"""Sample only orientation, illuminance, proximity, compass. Never set rotation."""
import sys,time,dbus
bus=dbus.SystemBus()
api='net.hadess.SensorProxy'
if not bus.name_has_owner(api):sys.exit("No active sensor proxy")
service=bus.get_name_owner(api)
path='/net/hadess/SensorProxy'
mode=sys.argv[1]
claims=[]
items=[]
for key,flag,reading in [('Accelerometer','Accelerometer','AccelerometerOrientation'),
                         ('Light','AmbientLight','LightLevel'),
                         ('Proximity','Proximity','ProximityNear'),('Compass','Compass','CompassHeading')]:
    ext=key=='Compass'
    obj=bus.get_object(service,path+('/Compass' if ext else ''),introspect=False)
    iface=api+('.Compass' if ext else '')
    props=dbus.Interface(obj,dbus.PROPERTIES_IFACE)
    try:
        has=bool(props.Get(iface,'Has'+flag,timeout=2))
        print(key,'available',has)
        if not has:continue
        if mode!='sensor-status':
            ctrl=dbus.Interface(obj,iface)
            getattr(ctrl,'Claim'+key)(timeout=5)
            claims.append((ctrl,key))
        items.append((props,iface,reading))
    except dbus.DBusException as e:print(key,e.get_dbus_name())
def sample():
    row=[]
    for prop,iface,key in items:
        value=prop.Get(iface,key,timeout=2)
        if isinstance(value,dbus.Double):value=round(float(value),2)
        row.append(str(value))
    return ' '.join(row)
try:
    prior=None
    start=time.monotonic()
    print('fields',*(i[2] for i in items))
    while True:
        now=sample()
        t=time.monotonic()-start
        if prior!=now:
            print(round(t,2),now)
            prior=now
        if mode=='sensor-status' or t>=(45 if mode=='sensor-watch' else 5):break
        time.sleep(.25)
finally:
    for ctrl,key in reversed(claims):
        try:getattr(ctrl,'Release'+key)(timeout=3)
        except dbus.DBusException as e:print('release',key,e.get_dbus_name())

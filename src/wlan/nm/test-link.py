"""Execute the patch's decision function against mocked platform state and real GObjects."""
import shlex
import subprocess
import tempfile
from pathlib import Path

patch = Path(__file__).with_name('resume.patch')
lines = patch.read_text().split('@@ -', 2)[1].splitlines()
func = '\n'.join(row[1:] for row in lines if row.startswith('+'))
assert func.startswith('/* Keep') and func.rstrip().endswith('}')
mock = r"""
#include <glib-object.h>
typedef GObject NMActRequest;
typedef int NMEtherAddr;
typedef struct { int platform; } NMManagerPrivate;
typedef NMManagerPrivate NMManager;
typedef struct {
    NMActRequest *request;
    int wifi, idx, active, managed, connected, mode, valid, id;
} NMDevice;
static int policy;
#define NM_MANAGER_GET_PRIVATE(m) (m)
#define nm_device_get_act_request(d) ((d)->request)
#define nm_device_get_device_type(d) ((d)->wifi)
#define NM_DEVICE_TYPE_WIFI 1
#define nm_device_get_ip_ifindex(d) ((d)->idx)
#define nm_device_get_state(d) ((d)->active)
#define NM_DEVICE_STATE_ACTIVATED 1
#define nm_device_get_managed(d, x) ((d)->managed)
#define g_file_test(path, flags) policy
#define nm_platform_link_is_connected(p, i) ((p) && device->connected)
#define nm_platform_wifi_get_mode(p, i) (device->mode)
#define _NM_802_11_MODE_INFRA 1
#define nm_platform_wifi_get_station(p,i,dest,q,r) ((*(dest) = device->id), device->valid)
#define nm_ether_addr_is_valid(addr) (*(addr) > 0)
#define nm_ether_addr_equal(a,b) (*(a) == *(b))
#define nm_memdup g_memdup2
#define _LOGI(...) ((void)0)
"""
cases = r"""
int main(void) {
    NMManager mgr = {1};
    GObject *one = g_object_new(G_TYPE_OBJECT, NULL);
    GObject *two = g_object_new(G_TYPE_OBJECT, NULL);
    NMDevice normal = { one, 1, 2, 1, 1, 1, 1, 1, 33 };
    policy = 1;
    g_assert_false(pdx234_wlan_link(&mgr, &normal, FALSE));
    for (int i = 0; i < 12; i++) {
        NMDevice d = normal;
        policy = 1;
        g_assert_false(pdx234_wlan_link(&mgr, &d, TRUE));
        switch (i) {
        case 0: break;
        case 1: d.wifi = 0; break;
        case 2: d.idx = 0; break;
        case 3: d.active = 0; break;
        case 4: d.managed = 0; break;
        case 5: d.connected = 0; break;
        case 6: d.mode = 0; break;
        case 7: d.valid = 0; break;
        case 8: d.id = 0; break;
        case 9: d.id++; break;
        case 10: d.request = two; break;
        case 11: policy = 0; break;
        }
        g_assert_cmpint(pdx234_wlan_link(&mgr, &d, FALSE), ==, (i == 0));
        g_assert_false(pdx234_wlan_link(&mgr, &d, FALSE));
    }
    g_object_unref(one);
    g_object_unref(two);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / 'check'
    flags = subprocess.check_output(['pkg-config','--cflags','--libs','gobject-2.0'], text=True)
    subprocess.run(['cc','-Wall','-Werror','-x','c','-','-o',str(path),*shlex.split(flags)],
                   input=mock + func + cases, text=True, check=True)
    subprocess.run([path], check=True)
print('NM station decision passed, same AP allowed once, 11 fallback cases')

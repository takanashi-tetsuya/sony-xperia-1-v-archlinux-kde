/* Early boot only. Select the single USIM of slot 1 when MPSS hasn't
 * provisioned any GW primary. Do not detach active sessions or submit PINs. */
#include <stdio.h>
#include <libqmi-glib.h>
#include <libqrtr-glib.h>
typedef QmiMessageUimGetCardStatusOutputCardStatusCardsElement Card;
typedef QmiMessageUimGetCardStatusOutputCardStatusCardsElementApplicationsElementV2 App;
static GAsyncResult *pending;
static void ready(GObject *object,GAsyncResult *res,gpointer ctx) {
    pending=g_object_ref(res);
}
static GAsyncResult *wait_result(void) {
    while(!pending) g_main_context_iteration(NULL,TRUE);
    return g_steal_pointer(&pending);
}
static G_GNUC_UNUSED int select_sim(QmiClientUim *uim) {
    gboolean requested=FALSE;
    for(unsigned attempt=0;attempt<12;attempt++) {
        if(attempt)g_usleep(500000);
        qmi_client_uim_get_card_status(uim,NULL,3,NULL,ready,NULL);
        g_autoptr(GAsyncResult) result=wait_result();
        g_autoptr(QmiMessageUimGetCardStatusOutput) out=qmi_client_uim_get_card_status_finish(uim,result,NULL);
        GArray *cards=NULL;
        guint16 primary,secondary;
        if(!out || !qmi_message_uim_get_card_status_output_get_result(out,NULL) ||
            !qmi_message_uim_get_card_status_output_get_card_status(out,&primary,NULL,&secondary,NULL,&cards,NULL) ||
            !cards || !cards->len)continue;
        if(primary!=0xffff) {
            if((primary>>8)!=0){puts("UIM: leaving existing subscription alone");return 0;}
            printf("UIM: SIM1 primary active, selected=%d\n",requested);
            return 0;
        }
        Card *slot=&g_array_index(cards,Card,0);
        if(slot->card_state!=QMI_UIM_CARD_STATE_PRESENT || !slot->applications)continue;
        if((secondary>>8)==0){puts("UIM: SIM1 already secondary, skipping");return 0;}
        if(requested)continue;
        GArray *aid=NULL;
        for(unsigned i=0;i<slot->applications->len;i++) {
            App *app=&g_array_index(slot->applications,App,i);
            if(app->type!=QMI_UIM_CARD_APPLICATION_TYPE_USIM)continue;
            if(aid){puts("UIM: multiple USIM applications, skipping");return 0;}
            aid=app->application_identifier_value;
        }
        if(!aid || !aid->len || aid->len>16)continue;
        g_autoptr(QmiMessageUimChangeProvisioningSessionInput) in=qmi_message_uim_change_provisioning_session_input_new();
        if(!qmi_message_uim_change_provisioning_session_input_set_session_change(in,QMI_UIM_SESSION_TYPE_PRIMARY_GW_PROVISIONING,TRUE,NULL) ||
           !qmi_message_uim_change_provisioning_session_input_set_application_information(in,1,aid,NULL))return 2;
        qmi_client_uim_change_provisioning_session(uim,in,5,NULL,ready,NULL);
        g_autoptr(GAsyncResult) ack=wait_result();
        g_autoptr(QmiMessageUimChangeProvisioningSessionOutput) ret=qmi_client_uim_change_provisioning_session_finish(uim,ack,NULL);
        g_autoptr(GError) error=NULL;
        if(!ret || !qmi_message_uim_change_provisioning_session_output_get_result(ret,&error))
            printf("UIM: activation result %d, rechecking\n",error?error->code:-1);
        requested=TRUE;
    }
    puts("UIM: no primary on SIM1, deferring to ModemManager");
    return 0;
}
#ifdef OBSERVE_VOICE
#include "observe.c"
#define SERVICE QMI_SERVICE_VOICE
#define process(c) observe(QMI_CLIENT_VOICE(c))
#elif defined(PROBE_IMS)
#include "imsa.c"
#define SERVICE QMI_SERVICE_IMSA
#define process(c) ims_status(QMI_CLIENT_IMSA(c))
#else
#define SERVICE QMI_SERVICE_UIM
#define process(c) select_sim(QMI_CLIENT_UIM(c))
#endif
int main(void) {
    qrtr_bus_new(500,NULL,ready,NULL);
    g_autoptr(GAsyncResult) a=wait_result();
    g_autoptr(QrtrBus) bus=qrtr_bus_new_finish(a,NULL);
    QrtrNode *node=bus?qrtr_bus_peek_node(bus,0):NULL;
    if(!node)return 3;
    qmi_device_new_from_node(node,NULL,ready,NULL);
    g_autoptr(GAsyncResult) b=wait_result();
    g_autoptr(QmiDevice) dev=qmi_device_new_from_node_finish(b,NULL);
    if(!dev)return 4;
    qmi_device_open(dev,QMI_DEVICE_OPEN_FLAGS_NONE,5,NULL,ready,NULL);
    g_autoptr(GAsyncResult) c=wait_result();
    if(!qmi_device_open_finish(dev,c,NULL))return 5;
    qmi_device_allocate_client(dev,SERVICE,QMI_CID_NONE,4,NULL,ready,NULL);
    g_autoptr(GAsyncResult) d=wait_result();
    g_autoptr(QmiClient) uim=qmi_device_allocate_client_finish(dev,d,NULL);
    if(!uim)return 6;
    int rc=process(uim);
    qmi_device_release_client(dev,uim,QMI_DEVICE_RELEASE_CLIENT_FLAGS_RELEASE_CID,3,NULL,ready,NULL);
    g_autoptr(GAsyncResult) e=wait_result();
    qmi_device_release_client_finish(dev,e,NULL);
    return rc;
}

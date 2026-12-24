/* Query IMS status on the primary subscription without configuring bearers. */
static int ims_status(QmiClientImsa *ims) {
    g_autoptr(QmiMessageImsaBindInput) in=qmi_message_imsa_bind_input_new();
    if(!qmi_message_imsa_bind_input_set_binding(in,0,NULL))return 11;
    qmi_client_imsa_bind(ims,in,4,NULL,ready,NULL);
    g_autoptr(GAsyncResult) r=wait_result();
    g_autoptr(QmiMessageImsaBindOutput) b=qmi_client_imsa_bind_finish(ims,r,NULL);
    if(!b || !qmi_message_imsa_bind_output_get_result(b,NULL))return 12;
    qmi_client_imsa_get_ims_registration_status(ims,NULL,4,NULL,ready,NULL);
    g_autoptr(GAsyncResult) r1=wait_result();
    g_autoptr(QmiMessageImsaGetImsRegistrationStatusOutput) reg=qmi_client_imsa_get_ims_registration_status_finish(ims,r1,NULL);
    QmiImsaImsRegistrationStatus status;
    if(reg && qmi_message_imsa_get_ims_registration_status_output_get_ims_registration_status(reg,&status,NULL))
        printf("IMS registration: %d\n",status);
    else puts("IMS registration unavailable");
    qmi_client_imsa_get_ims_services_status(ims,NULL,4,NULL,ready,NULL);
    g_autoptr(GAsyncResult) r2=wait_result();
    g_autoptr(QmiMessageImsaGetImsServicesStatusOutput) svc=qmi_client_imsa_get_ims_services_status_finish(ims,r2,NULL);
    QmiImsaServiceStatus voice;
    if(svc && qmi_message_imsa_get_ims_services_status_output_get_ims_voice_service_status(svc,&voice,NULL))
        printf("IMS voice: %d\n",voice);
    else puts("IMS voice unavailable");
    QmiImsaRegistrationTechnology tech;
    if(svc && qmi_message_imsa_get_ims_services_status_output_get_ims_voice_service_registration_technology(svc,&tech,NULL)){
        const char *rat=qmi_imsa_registration_technology_get_string(tech);
        printf("IMS voice access: %s\n",rat?rat:"unknown");
    }
    QmiImsaServiceStatus sms;
    if(svc && qmi_message_imsa_get_ims_services_status_output_get_ims_sms_service_status(svc,&sms,NULL))
        printf("IMS SMS: %d\n",sms);
    return 0;
}

/* Diagnostic-only QMI VOICE client. Ask for call notifications only.
 * Do not request phone numbers, access audio samples, or control calls. */
static void on_status(QmiClientVoice *client, QmiIndicationVoiceAllCallStatusOutput *event, gpointer ctx) {
    GArray *calls = NULL;
    if (!qmi_indication_voice_all_call_status_output_get_call_information(event, &calls, NULL) || !calls)
        return;
    for (guint i = 0; i < calls->len; i++) {
        QmiIndicationVoiceAllCallStatusOutputCallInformationCall c =
            g_array_index(calls, QmiIndicationVoiceAllCallStatusOutputCallInformationCall, i);
        const char *st = qmi_voice_call_state_get_string(c.state);
        const char *mode = qmi_voice_call_mode_get_string(c.mode);
        const char *type = qmi_voice_call_type_get_string(c.type);
        printf("%.3f VOICE state=%s type=%s mode=%s\n", g_get_monotonic_time()/1e6,
               st ? st : "unknown", type ? type : "unknown", mode ? mode : "unknown");
        fflush(stdout);
    }
}
static gboolean done_observing(gpointer data) {
    g_main_loop_quit(data);
    return G_SOURCE_REMOVE;
}
static int observe(QmiClientVoice *client) {
    g_autoptr(QmiMessageVoiceIndicationRegisterInput) input = qmi_message_voice_indication_register_input_new();
    if (!qmi_message_voice_indication_register_input_set_call_notification_events(input, TRUE, NULL))
        return 21;
    g_signal_connect(client, "all-call-status", G_CALLBACK(on_status), NULL);
    qmi_client_voice_indication_register(client, input, 4, NULL, ready, NULL);
    g_autoptr(GAsyncResult) res = wait_result();
    g_autoptr(QmiMessageVoiceIndicationRegisterOutput) reply = qmi_client_voice_indication_register_finish(client, res, NULL);
    if (!reply || !qmi_message_voice_indication_register_output_get_result(reply, NULL))
        return 22;
    puts("VOICE observer ready");
    fflush(stdout);
    g_autoptr(GMainLoop) loop = g_main_loop_new(NULL, FALSE);
    g_timeout_add_seconds(85, done_observing, loop);
    g_main_loop_run(loop);
    return 0;
}

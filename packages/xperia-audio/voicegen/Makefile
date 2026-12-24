# Host tools only. src/voice/build-host supplies pinned AudioReach sources.
ARGS := build/args
GPR := $(ARGS)/gpr
GPR_SOURCES := $(addprefix $(GPR)/core/src/, gpr_drv.c gpr_list.c gpr_main.c gpr_memq.c \
	gpr_drv_island.c gpr_list_island.c gpr_memq_island.c hash_based/gpr_session.c \
	hash_based/gpr_session_island.c) \
	$(GPR)/ext/dynamic_allocation/src/gpr_dynamic_allocation.c \
	$(GPR)/ext/logging/src/gpr_log_generic.c $(GPR)/ext/logging/stub_src/gpr_log_diag_stub.c
GPR_INCLUDES := $(addprefix -I$(GPR)/, api api/private core/inc core/inc/ar_utils/generic \
	core/src ext/logging/inc ext/dynamic_allocation/inc) \
	$(addprefix -I$(ARGS)/, ar_osal/api ar_util/api spf/api/ar_utils spf/api/apm spf/api/modules)
GSL_INCLUDES := $(addprefix -I$(ARGS)/, gsl/api ar_osal/api spf/api/apm spf/api/ar_utils \
	spf/api/modules spf/api/vcpm)

.PHONY: all
all: build/voicegen build/lib/libar-gpr.so.1

# GPR with the ADSP datalink replaced by the recorder, under the soname GSL loads.
build/lib/libar-gpr.so.1: fakedsp.c $(ARGS)/gsl/.libs/libar-gsl.so
	mkdir -p build/lib
	$(CC) -shared -fPIC -O1 -g -D_GNU_SOURCE -DSESSION_ARRAY_SIZE=200 -Wno-error $(GPR_INCLUDES) \
		$(GPR_SOURCES) fakedsp.c -Wl,-soname,libar-gpr.so.1 -o $@ \
		-L$(ARGS)/ar_osal/.libs -lar-osal -lpthread

build/voicegen: voicegen.c $(ARGS)/gsl/.libs/libar-gsl.so
	$(CC) -g -Wall -o $@ voicegen.c $(GSL_INCLUDES) -L$(ARGS)/gsl/.libs -lar-gsl

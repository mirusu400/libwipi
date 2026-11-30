# Reusable native WIPI-C application build for implemented install profiles.

LIBWIPI_APPLICATION_MK_DIR := $(dir $(abspath $(lastword $(MAKEFILE_LIST))))
LIBWIPI_ROOT ?= $(abspath $(LIBWIPI_APPLICATION_MK_DIR)..)

API_LEVEL ?= 1.2.1
PROFILE ?= lgt-raptor
INSTALL_PROFILE ?= aram-wie-raptor

include $(LIBWIPI_ROOT)/mk/wipi.mk

ifeq ($(strip $(APP_AID)),)
$(error APP_AID is required before including mk/application.mk)
endif
APP_NAME ?= $(APP_AID)
APP_SOURCES ?= main.c
APP_RESOURCES ?=
PYTHON ?= python3

ifeq ($(filter $(API_LEVEL)/$(PROFILE)/$(INSTALL_PROFILE),1.2.1/ktf-samsung/aram-ktf 1.2.1/ktf-samsung/sch-w8300-qpst-probe 1.2.1/lgt-raptor/aram-raptor 1.2.1/lgt-raptor/aram-wie-raptor),)
$(error mk/application.mk requires an implemented WIPI-C install profile)
endif

APP_BUILD_DIR := build/wipi-$(API_LEVEL)/$(PROFILE)/$(INSTALL_PROFILE)
APP_OBJECTS := $(addprefix $(APP_BUILD_DIR)/,$(APP_SOURCES:.c=.o))
APP_RESOURCE_FILES := $(foreach resource,$(APP_RESOURCES),\
	$(firstword $(subst =, ,$(resource))))
APP_RESOURCE_ARGS := $(foreach resource,$(APP_RESOURCES),\
	--resource $(resource))
APP_PACKAGE_NAME := $(APP_AID).zip
ifeq ($(INSTALL_PROFILE),sch-w8300-qpst-probe)
APP_PACKAGE_NAME := $(APP_AID)-BUILD$(WIPI_INSTALL_PROBE_BUILD).zip
endif
APP_PACKAGE := $(APP_BUILD_DIR)/$(APP_PACKAGE_NAME)
LIBWIPI_LIBRARY := $(LIBWIPI_ROOT)/build/wipi-$(API_LEVEL)/$(PROFILE)/$(INSTALL_PROFILE)/lib/libwipi.a
APP_KTF_PACKAGE_ARGS := --name "$(APP_NAME)"

ifeq ($(INSTALL_PROFILE),sch-w8300-qpst-probe)
ifneq ($(APP_AID),$(WIPI_INSTALL_SLOT_AID))
$(error sch-w8300-qpst-probe is bound to slot $(WIPI_INSTALL_SLOT_AID))
endif
APP_KTF_PACKAGE_ARGS := --slot-replacement
ifeq ($(WIPI_INSTALL_JAR_MANIFEST_MODE),absent)
APP_KTF_PACKAGE_ARGS += --no-manifest
else ifeq ($(WIPI_INSTALL_JAR_MANIFEST_MODE),midlet)
APP_KTF_PACKAGE_ARGS += --midlet-manifest \
	--name "$(WIPI_INSTALL_MIDLET_NAME)" \
	--vendor "$(WIPI_INSTALL_MIDLET_VENDOR)" \
	--version "$(WIPI_INSTALL_MIDLET_VERSION)" \
	--main-class "$(WIPI_INSTALL_MAIN_CLASS)"
else
$(error sch-w8300-qpst-probe has an unsupported JAR manifest mode)
endif
endif

.PHONY: all package inspect clean FORCE

all: package
package: $(APP_PACKAGE)

$(APP_BUILD_DIR)/%.o: %.c
	@mkdir -p $(dir $@)
	$(CC) $(WIPI_CPPFLAGS) $(WIPI_PROFILE_CPPFLAGS) $(WIPI_CFLAGS) \
		$(CPPFLAGS) $(CFLAGS) -c $< -o $@

FORCE:

$(LIBWIPI_LIBRARY): FORCE
	$(MAKE) --no-print-directory -C $(LIBWIPI_ROOT) API_LEVEL=$(API_LEVEL) \
		PROFILE=$(PROFILE) INSTALL_PROFILE=$(INSTALL_PROFILE) \
		CROSS_COMPILE=$(CROSS_COMPILE) library

ifneq ($(filter $(INSTALL_PROFILE),aram-ktf sch-w8300-qpst-probe),)
APP_METADATA_OBJECT := $(APP_BUILD_DIR)/libwipi/ktf_metadata.o
APP_ELF := $(APP_BUILD_DIR)/client.elf
APP_CLIENT := $(APP_BUILD_DIR)/client.bin

$(APP_METADATA_OBJECT): $(LIBWIPI_ROOT)/src/container/ktf_metadata.S
	@mkdir -p $(dir $@)
	$(CC) $(WIPI_CPPFLAGS) $(WIPI_PROFILE_CPPFLAGS) $(WIPI_ASFLAGS) \
		$(CPPFLAGS) $(ASFLAGS) -c $< -o $@

ifeq ($(INSTALL_PROFILE),sch-w8300-qpst-probe)
APP_BODY_HEADER_OBJECT := $(APP_BUILD_DIR)/libwipi/ktf_reloc_body.o
APP_STUB_OBJECT := $(APP_BUILD_DIR)/libwipi/ktf_reloc_stub.o
APP_STUB := $(APP_BUILD_DIR)/ktf_reloc_stub.bin
APP_BODY := $(APP_BUILD_DIR)/client.body.bin

$(APP_BODY_HEADER_OBJECT): $(LIBWIPI_ROOT)/src/container/ktf_reloc_body.S
	@mkdir -p $(dir $@)
	$(CC) $(WIPI_CPPFLAGS) $(WIPI_PROFILE_CPPFLAGS) $(WIPI_ASFLAGS) \
		$(CPPFLAGS) $(ASFLAGS) -c $< -o $@

$(APP_STUB_OBJECT): $(LIBWIPI_ROOT)/src/container/ktf_reloc_stub.S
	@mkdir -p $(dir $@)
	$(CC) $(WIPI_CPPFLAGS) $(WIPI_PROFILE_CPPFLAGS) $(WIPI_ASFLAGS) \
		$(CPPFLAGS) $(ASFLAGS) -c $< -o $@

$(APP_STUB): $(APP_STUB_OBJECT)
	$(OBJCOPY) -O binary $< $@

$(APP_ELF): $(APP_OBJECTS) $(APP_BODY_HEADER_OBJECT) \
		$(APP_METADATA_OBJECT) $(LIBWIPI_LIBRARY) $(LIBWIPI_ROOT)/ld/ktf-reloc.ld
	$(CC) $(WIPI_ARCH_FLAGS) -nostdlib -Wl,--build-id=none \
		-Wl,--gc-sections -Wl,--strip-debug -Wl,--emit-relocs \
		-Wl,-u,__wipi_ktf_body_header -T $(LIBWIPI_ROOT)/ld/ktf-reloc.ld \
		-o $@ $(APP_BODY_HEADER_OBJECT) $(APP_OBJECTS) \
		$(APP_METADATA_OBJECT) $(LIBWIPI_LIBRARY) -lgcc $(APP_LDFLAGS)

$(APP_BODY): $(APP_ELF)
	$(OBJCOPY) -O binary $< $@

$(APP_CLIENT): $(APP_ELF) $(APP_BODY) $(APP_STUB) \
		$(LIBWIPI_ROOT)/tools/build_ktf_client.py
	$(PYTHON) $(LIBWIPI_ROOT)/tools/build_ktf_client.py --elf $(APP_ELF) \
		--body $(APP_BODY) --stub $(APP_STUB) --readelf $(READELF) \
		--output $@
else
$(APP_ELF): $(APP_OBJECTS) $(APP_METADATA_OBJECT) $(LIBWIPI_LIBRARY) \
		$(LIBWIPI_ROOT)/ld/ktf.ld
	$(CC) $(WIPI_ARCH_FLAGS) -nostdlib -Wl,--build-id=none \
		-Wl,--gc-sections -Wl,--strip-debug -Wl,-u,_start \
		-T $(LIBWIPI_ROOT)/ld/ktf.ld -o $@ $(APP_OBJECTS) \
		$(APP_METADATA_OBJECT) $(LIBWIPI_LIBRARY) -lgcc $(APP_LDFLAGS)

$(APP_CLIENT): $(APP_ELF)
	$(OBJCOPY) -O binary $< $@
endif

$(APP_PACKAGE): $(APP_ELF) $(APP_CLIENT) $(APP_RESOURCE_FILES) \
		$(LIBWIPI_ROOT)/tools/package_ktf.py
	$(PYTHON) $(LIBWIPI_ROOT)/tools/package_ktf.py --client $(APP_CLIENT) \
		--elf $(APP_ELF) --nm $(NM) --output $@ --aid $(APP_AID) \
		$(APP_KTF_PACKAGE_ARGS) $(APP_RESOURCE_ARGS)

inspect: $(APP_PACKAGE)
	$(PYTHON) $(LIBWIPI_ROOT)/tools/package_ktf.py --inspect $(APP_PACKAGE) \
		$(APP_KTF_PACKAGE_ARGS)
else
APP_METADATA_OBJECT := $(APP_BUILD_DIR)/libwipi/raptor_metadata.o
APP_ELF := $(APP_BUILD_DIR)/binary.mod

$(APP_METADATA_OBJECT): $(LIBWIPI_ROOT)/src/container/raptor_metadata.S
	@mkdir -p $(dir $@)
	$(CC) $(WIPI_CPPFLAGS) $(WIPI_PROFILE_CPPFLAGS) $(WIPI_ASFLAGS) \
		$(CPPFLAGS) $(ASFLAGS) -c $< -o $@

$(APP_ELF): $(APP_OBJECTS) $(APP_METADATA_OBJECT) $(LIBWIPI_LIBRARY) \
		$(LIBWIPI_ROOT)/ld/raptor.ld
	$(CC) $(WIPI_ARCH_FLAGS) -nostdlib -Wl,--build-id=none \
		-Wl,--gc-sections -Wl,--strip-debug -Wl,-u,_start \
		-T $(LIBWIPI_ROOT)/ld/raptor.ld -o $@ $(APP_OBJECTS) \
		$(APP_METADATA_OBJECT) $(LIBWIPI_LIBRARY) -lgcc $(APP_LDFLAGS)

$(APP_PACKAGE): $(APP_ELF) $(APP_RESOURCE_FILES) \
		$(LIBWIPI_ROOT)/tools/package_raptor.py
	$(PYTHON) $(LIBWIPI_ROOT)/tools/package_raptor.py --binary $(APP_ELF) \
		--output $@ --aid $(APP_AID) --name "$(APP_NAME)" \
		$(APP_RESOURCE_ARGS)

inspect: $(APP_PACKAGE)
	$(PYTHON) $(LIBWIPI_ROOT)/tools/package_raptor.py --inspect $(APP_PACKAGE)
endif

clean:
	$(RM) $(APP_OBJECTS) $(APP_METADATA_OBJECT) $(APP_ELF) $(APP_CLIENT) \
		$(APP_BODY_HEADER_OBJECT) $(APP_STUB_OBJECT) $(APP_STUB) $(APP_BODY) \
		$(APP_PACKAGE)

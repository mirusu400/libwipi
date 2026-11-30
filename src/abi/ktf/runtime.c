#include <stdint.h>
#include <wipi/clet.h>
#include <wipi/constants.h>
#include <wipi/runtime.h>
#include <wipi/types.h>
#include <wipi/wipi.h>

extern const M_Char __wipi_ktf_class_name[];
#if defined(LIBWIPI_INSTALL_SCH_W8300_QPST_PROBE)
extern const M_Addr __wipi_ktf_main_class[];
#else
/* The ARAM profile patches these headers once the host classes are loaded. */
extern M_Addr __wipi_ktf_main_class[];
extern M_Addr __wipi_ktf_class_descriptor[];
extern M_Addr __wipi_ktf_card_class[];
extern M_Addr __wipi_ktf_card_descriptor[];
extern const M_Char __wipi_ktf_card_class_name[];
#endif

#if !defined(LIBWIPI_PROFILE_KTF_SAMSUNG)
#error "KTF runtime requires the KTF ABI profile"
#endif

typedef M_Addr (*WipiKtfGetInterface)(const M_Char *name);

static const M_Char wipi_ktf_kernel_interface_name[] =
    "WIPIC_knlInterface";

#if defined(LIBWIPI_INSTALL_SCH_W8300_QPST_PROBE)
extern const M_Byte __wipi_ktf_body_header[];
extern const M_Byte __bss_end[];
static M_Addr wipi_ktf_exe_state;
#endif

static M_Boolean wipi_ktf_string_equal(const M_Char *left,
                                       const M_Char *right)
{
    if (left == (const M_Char *)0 || right == (const M_Char *)0) {
        return M_FALSE;
    }
    while (*left != '\0' && *left == *right) {
        ++left;
        ++right;
    }
    return *left == *right ? M_TRUE : M_FALSE;
}

#if !defined(LIBWIPI_INSTALL_SCH_W8300_QPST_PROBE)
/*
 * Java bridge for the ARAM profile.
 *
 * The host delivers keys and paint requests to the Card that owns the display,
 * never to the native Clet directly. LibwipiClet therefore pushes a native
 * Card subclass whose paint/keyNotify methods forward to the Clet callbacks.
 *
 * Host layout (word indices):
 *   InitParam4:       [5] java_new(class), [8] java_class_load(out, name)
 *   WIPI_JBInterface: [4] get_java_method(class, ".descriptor+name")
 * Java method bodies are called as body(unused, receiver, args...); a static
 * method has no receiver.
 */
enum {
    WIPI_KTF_HOST_JAVA_NEW = 5,
    WIPI_KTF_HOST_CLASS_LOAD = 8,
    WIPI_KTF_JB_GET_METHOD = 4,
    WIPI_KTF_CLASS_DESCRIPTOR = 2,
    WIPI_KTF_DESCRIPTOR_PARENT = 2,
    WIPI_KTF_DESCRIPTOR_COUNTS = 6,
    WIPI_KTF_KWIS_KEY_PRESSED = 1,
    WIPI_KTF_KWIS_KEY_RELEASED = 2,
    WIPI_KTF_KWIS_KEY_REPEATED = 3
};

typedef M_Addr (*WipiKtfJavaNew)(M_Addr class_header);
typedef M_Int32 (*WipiKtfClassLoad)(M_Addr *out, const M_Char *name);
typedef M_Addr (*WipiKtfGetMethod)(M_Addr class_header, const M_Char *name);
typedef M_Addr (*WipiKtfJavaBody)(M_Addr unused, M_Addr first, M_Addr second);

static const M_Char wipi_ktf_java_interface_name[] = "WIPI_JBInterface";
static const M_Char wipi_ktf_jlet_class_name[] = "org/kwis/msp/lcdui/Jlet";
static const M_Char wipi_ktf_card_parent_name[] = "org/kwis/msp/lcdui/Card";
static const M_Char wipi_ktf_display_class_name[] =
    "org/kwis/msp/lcdui/Display";
static const M_Char wipi_ktf_card_init_name[] = ".()V+<init>";
static const M_Char wipi_ktf_get_display_name[] =
    ".(Ljava/lang/String;)Lorg/kwis/msp/lcdui/Display;+getDisplay";
static const M_Char wipi_ktf_push_card_name[] =
    ".(Lorg/kwis/msp/lcdui/Card;)V+pushCard";

static M_Addr wipi_ktf_host;
static M_Addr wipi_ktf_java_bridge;
static M_Boolean wipi_ktf_clet_started;

M_Int32 __wipi_ktf_card_init(M_Addr environment, M_Addr instance);

static M_Addr wipi_ktf_table_word(M_Addr table, M_Uint32 index)
{
    if (table == 0u) {
        return 0u;
    }
    return ((const volatile M_Addr *)(uintptr_t)table)[index];
}

static M_Addr wipi_ktf_load_class(const M_Char *name)
{
    M_Addr loader = wipi_ktf_table_word(wipi_ktf_host,
                                        WIPI_KTF_HOST_CLASS_LOAD);
    M_Addr loaded = 0u;

    if (loader == 0u ||
        ((WipiKtfClassLoad)(uintptr_t)loader)(&loaded, name) != 0) {
        return 0u;
    }
    return loaded;
}

static M_Addr wipi_ktf_method_body(M_Addr class_header, const M_Char *name)
{
    M_Addr lookup = wipi_ktf_table_word(wipi_ktf_java_bridge,
                                        WIPI_KTF_JB_GET_METHOD);
    M_Addr method;

    if (class_header == 0u || lookup == 0u) {
        return 0u;
    }
    method = ((WipiKtfGetMethod)(uintptr_t)lookup)(class_header, name);
    return method == 0u ? 0u : wipi_ktf_table_word(method, 0u);
}

/*
 * The parent of a native class is a host class, so it cannot be linked
 * statically: patch each descriptor once the host can load the parent.
 */
static void wipi_ktf_link_class(M_Addr *descriptor, const M_Char *parent_name)
{
    M_Addr parent = wipi_ktf_load_class(parent_name);
    M_Addr parent_descriptor;
    M_Uint32 inherited_fields;

    if (parent == 0u) {
        return;
    }
    parent_descriptor = wipi_ktf_table_word(parent, WIPI_KTF_CLASS_DESCRIPTOR);
    if (parent_descriptor == 0u) {
        return;
    }
    inherited_fields =
        wipi_ktf_table_word(parent_descriptor, WIPI_KTF_DESCRIPTOR_COUNTS) >> 16;
    descriptor[WIPI_KTF_DESCRIPTOR_PARENT] = parent;
    descriptor[WIPI_KTF_DESCRIPTOR_COUNTS] += inherited_fields << 16;
}

static void wipi_ktf_link_classes(void)
{
    wipi_ktf_link_class(__wipi_ktf_class_descriptor,
                        wipi_ktf_jlet_class_name);
    wipi_ktf_link_class(__wipi_ktf_card_descriptor,
                        wipi_ktf_card_parent_name);
}

static void wipi_ktf_show_card(void)
{
    M_Addr display_class = wipi_ktf_load_class(wipi_ktf_display_class_name);
    M_Addr new_object =
        wipi_ktf_table_word(wipi_ktf_host, WIPI_KTF_HOST_JAVA_NEW);
    M_Addr get_display =
        wipi_ktf_method_body(display_class, wipi_ktf_get_display_name);
    M_Addr push_card =
        wipi_ktf_method_body(display_class, wipi_ktf_push_card_name);
    M_Addr display;
    M_Addr card;

    if (new_object == 0u || get_display == 0u || push_card == 0u ||
        __wipi_ktf_card_descriptor[WIPI_KTF_DESCRIPTOR_PARENT] == 0u) {
        return;
    }
    display = ((WipiKtfJavaBody)(uintptr_t)get_display)(0u, 0u, 0u);
    card = ((WipiKtfJavaNew)(uintptr_t)new_object)(
        (M_Addr)(uintptr_t)__wipi_ktf_card_class);
    if (display == 0u || card == 0u) {
        return;
    }
    (void)__wipi_ktf_card_init(0u, card);
    (void)((WipiKtfJavaBody)(uintptr_t)push_card)(0u, display, card);
}

M_Int32 __wipi_ktf_card_init(M_Addr environment, M_Addr instance)
{
    M_Addr parent_class = wipi_ktf_load_class(wipi_ktf_card_parent_name);
    M_Addr parent_init =
        wipi_ktf_method_body(parent_class, wipi_ktf_card_init_name);

    (void)environment;
    if (parent_init != 0u) {
        (void)((WipiKtfJavaBody)(uintptr_t)parent_init)(0u, instance, 0u);
    }
    return M_SUCCESS;
}

M_Int32 __wipi_ktf_card_paint(M_Addr environment, M_Addr instance,
                              M_Addr graphics)
{
    MC_GrpDisplayInfo display;

    (void)environment;
    (void)instance;
    (void)graphics;
    if (wipi_ktf_clet_started != M_TRUE ||
        MC_grpGetDisplayInfo(0, &display) != M_SUCCESS) {
        return M_SUCCESS;
    }
    paintClet(0, 0, (M_Int32)display.m_width, (M_Int32)display.m_height);
    return M_SUCCESS;
}

M_Int32 __wipi_ktf_card_key_notify(M_Addr environment, M_Addr instance,
                                   M_Int32 edge, M_Int32 key)
{
    (void)environment;
    (void)instance;
    if (wipi_ktf_clet_started != M_TRUE) {
        return M_FALSE;
    }
    /* KWIS key codes already match WIPI_CLET_KEY_* and the ASCII digits. */
    switch (edge) {
    case WIPI_KTF_KWIS_KEY_PRESSED:
    case WIPI_KTF_KWIS_KEY_REPEATED:
        handleCletEvent(WIPI_CLET_EVENT_KEY_PRESS, key, 0);
        break;
    case WIPI_KTF_KWIS_KEY_RELEASED:
        handleCletEvent(WIPI_CLET_EVENT_KEY_RELEASE, key, 0);
        break;
    default:
        return M_FALSE;
    }
    return M_TRUE;
}
#endif

M_Int32 __wipi_ktf_interface_init(M_Addr parameter0, M_Addr parameter1,
                                  M_Addr parameter2, M_Addr parameter3,
                                  M_Addr parameter4)
{
    const volatile M_Addr *host;
    WipiKtfGetInterface get_interface;
    M_Addr kernel_table;

    (void)parameter0;
    (void)parameter1;
    (void)parameter2;
    (void)parameter3;
    if (parameter4 == 0u) {
        return M_E_ERROR;
    }
    host = (const volatile M_Addr *)(uintptr_t)parameter4;
    if (host[0] == 0u) {
        return M_E_ERROR;
    }
    get_interface = (WipiKtfGetInterface)(uintptr_t)host[0];
#if !defined(LIBWIPI_INSTALL_SCH_W8300_QPST_PROBE)
    wipi_ktf_host = parameter4;
    wipi_ktf_java_bridge = get_interface(wipi_ktf_java_interface_name);
#endif
    kernel_table = get_interface(wipi_ktf_kernel_interface_name);
    return wipi_ktf_bind_kernel_interface(kernel_table);
}

M_Int32 __wipi_ktf_executable_init(void)
{
#if !defined(LIBWIPI_INSTALL_SCH_W8300_QPST_PROBE)
    wipi_ktf_link_classes();
#endif
    return M_SUCCESS;
}

#if defined(LIBWIPI_INSTALL_SCH_W8300_QPST_PROBE)
void __wipi_ktf_executable_fini(void)
{
}

M_Addr __wipi_ktf_get_state(void)
{
    return (M_Addr)(uintptr_t)&wipi_ktf_exe_state;
}

M_Int32 __wipi_ktf_set_state(M_Addr state)
{
    wipi_ktf_exe_state = state;
    return M_SUCCESS;
}

M_Int32 __wipi_ktf_contains_address(M_Addr address)
{
    M_Addr first = (M_Addr)(uintptr_t)__wipi_ktf_body_header;
    M_Addr end = (M_Addr)(uintptr_t)__bss_end;
    return address >= first && address < end ? M_TRUE : M_FALSE;
}
#endif

M_Addr __wipi_ktf_get_class(const M_Char *name)
{
#if !defined(LIBWIPI_INSTALL_SCH_W8300_QPST_PROBE)
    if (wipi_ktf_string_equal(name, __wipi_ktf_card_class_name) == M_TRUE) {
        return (M_Addr)(uintptr_t)__wipi_ktf_card_class;
    }
#endif
    if (wipi_ktf_string_equal(name, __wipi_ktf_class_name) != M_TRUE) {
        return 0u;
    }
    return (M_Addr)(uintptr_t)__wipi_ktf_main_class;
}

M_Int32 __wipi_ktf_java_constructor(M_Addr environment, M_Addr instance)
{
    (void)environment;
    (void)instance;
    return M_SUCCESS;
}

M_Int32 __wipi_ktf_java_start_app(M_Addr environment, M_Addr instance,
                                  M_Addr arguments)
{
    (void)environment;
    (void)instance;
    (void)arguments;
#if !defined(LIBWIPI_INSTALL_SCH_W8300_QPST_PROBE)
    /* Show the card first: the host routes keys and paints through it. */
    wipi_ktf_show_card();
#endif
    startClet(0, (M_Char **)0);
#if !defined(LIBWIPI_INSTALL_SCH_W8300_QPST_PROBE)
    wipi_ktf_clet_started = M_TRUE;
#endif
    return M_SUCCESS;
}

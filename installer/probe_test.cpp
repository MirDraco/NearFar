// Run the production device inspection. It has no install or registry-write path.
#define wmain setup_entry_not_used_in_test
#include "driver.cpp"
#undef wmain

int wmain() {
    // Absent/restart/blocked are valid findings; only a failed read is an error.
    const auto state = reportProbe();
    printf("driver-probe=%d\n", static_cast<int>(state));
    return state == policy::failed;
}

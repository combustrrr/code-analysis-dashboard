#include <stddef.h>

void clear_value(char *destination, size_t size) {
    if (size > 0) {
        destination[0] = '\0';
    }
}

// SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>
// The private dialog socket never carries a hardware challenge or a token.
#define INPUT_MAX 512
enum setup { FRESH=1, LEGACY=2, LINKED=3 };
struct input_lengths { uint16_t current,previous; };

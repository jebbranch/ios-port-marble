#ifndef MARBLE_SDK_COMPAT_H
#define MARBLE_SDK_COMPAT_H
#import <Metal/Metal.h>
#ifndef MTLMathModeFast
enum { MTLMathModeFast = 0, MTLMathModeRelaxed = 1, MTLMathModeSafe = 2 };
enum { MTLMathFloatingPointFunctionsFast = 0, MTLMathFloatingPointFunctionsPrecise = 1 };
#endif
#endif

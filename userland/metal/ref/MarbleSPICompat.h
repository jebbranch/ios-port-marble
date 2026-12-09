#ifndef MARBLE_SPI_COMPAT_H
#define MARBLE_SPI_COMPAT_H
#import <Metal/Metal.h>
/* SPI the reference tree calls and the public SDK does not declare. */
@interface NSObject (MarbleSharedEventSPI)
- (BOOL)waitUntilSignaledValue:(unsigned long long)value timeoutMS:(unsigned int)ms;
@end
#endif

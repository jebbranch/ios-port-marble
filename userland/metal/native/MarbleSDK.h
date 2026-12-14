// Local types for signatures added after the Xcode 15 SDK. Do not register
// protocols under system names or import newer Metal class symbols.
#pragma once
#import <Metal/Metal.h>
#include <TargetConditionals.h>
#if !TARGET_OS_IPHONE || defined(__arm64e__) || !defined(__arm64__)
#error Marble uses the arm64 iPhoneOS ABI
#endif
#define NM_MARBLE_IOS16 1
#if __IPHONE_OS_VERSION_MAX_ALLOWED < 180000
#define MTLResidencySet MarbleResidencySet
#define MTLAllocation MarbleAllocation
@protocol MarbleResidencySet <NSObject>
@end
@protocol MarbleAllocation <NSObject>
@property(readonly) NSUInteger allocatedSize;
@end
@interface MTLResidencySetDescriptor : NSObject
@property(copy) NSString *label;
@property NSUInteger initialCapacity;
@end
typedef NS_ENUM(NSInteger, MTLShaderValidation) { MTLShaderValidationDefault = 0 };
#endif
#if __IPHONE_OS_VERSION_MAX_ALLOWED < 260000
typedef NS_ENUM(NSUInteger, MTLBufferSparseTier) { MTLBufferSparseTierNone = 0 };
typedef NS_ENUM(NSUInteger, MTLTextureSparseTier) { MTLTextureSparseTierNone = 0 };
#endif

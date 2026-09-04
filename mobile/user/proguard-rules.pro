# Obfuscation is a delay mechanism, not a security boundary.
# The real boundary is architectural: prompts, orchestration and credentials
# live on the server (see docs/security.md, plan section 26).
-keepattributes Signature, InnerClasses, EnclosingMethod
-renamesourcefileattribute SourceFile
-keepattributes SourceFile,LineNumberTable

# Compose
-keep class androidx.compose.** { *; }
-dontwarn androidx.compose.**

# OkHttp / TLS
-dontwarn okhttp3.**
-dontwarn okio.**
-keepnames class okhttp3.internal.publicsuffix.PublicSuffixDatabase

# Never log secrets in release builds
-assumenosideeffects class android.util.Log {
    public static *** d(...);
    public static *** v(...);
}

# androidx.security:security-crypto pulls in Google Tink, which references
# ErrorProne annotations that are compile-time only and absent at runtime.
# They are annotations, so ignoring them is safe.
-dontwarn com.google.errorprone.annotations.**
-dontwarn javax.annotation.**
-dontwarn com.google.j2objc.annotations.**

# Tink loads key managers reflectively; keep them and their protobuf types.
-keep class com.google.crypto.tink.** { *; }
-dontwarn com.google.crypto.tink.**

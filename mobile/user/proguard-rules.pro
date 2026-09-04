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

-keepattributes Signature, InnerClasses, EnclosingMethod
-keep class androidx.compose.** { *; }
-dontwarn okhttp3.**
-dontwarn okio.**

# Never ship debug logging in the administrative console
-assumenosideeffects class android.util.Log {
    public static *** d(...);
    public static *** v(...);
}

# androidx.security:security-crypto -> Google Tink references compile-time-only
# ErrorProne/JSR-305 annotations that are absent at runtime.
-dontwarn com.google.errorprone.annotations.**
-dontwarn javax.annotation.**
-dontwarn com.google.j2objc.annotations.**

# Tink loads key managers reflectively.
-keep class com.google.crypto.tink.** { *; }
-dontwarn com.google.crypto.tink.**

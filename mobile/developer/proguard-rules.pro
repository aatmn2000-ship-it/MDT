-keepattributes Signature, InnerClasses, EnclosingMethod
-keep class androidx.compose.** { *; }
-dontwarn okhttp3.**
-dontwarn okio.**

# Never ship debug logging in the administrative console
-assumenosideeffects class android.util.Log {
    public static *** d(...);
    public static *** v(...);
}

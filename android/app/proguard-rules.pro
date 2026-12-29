# JavaCPP reaches these classes from native code and by reflection.
-keep class org.bytedeco.javacpp.** { *; }
-keep class org.bytedeco.leptonica.** { *; }
-keep class org.bytedeco.tesseract.** { *; }
-dontwarn org.bytedeco.**
-dontwarn org.osgi.**
-dontwarn org.apache.maven.**
-dontwarn org.slf4j.**

# PdfBox creates its security handlers and filters by reflection. JPEG 2000 support is an optional extra.
-keep class com.tom_roush.pdfbox.pdmodel.encryption.** { *; }
-keep class com.tom_roush.pdfbox.filter.** { *; }
-dontwarn com.gemalto.jp2.**

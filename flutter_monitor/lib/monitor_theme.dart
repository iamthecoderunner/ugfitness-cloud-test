import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

abstract final class MonitorTokens {
  static const canvas = Color(0xff09090b);
  static const surface = Color(0xff141416);
  static const elevated = Color(0xff1d1d21);
  static const border = Color(0xff34343a);
  static const controlBorder = Color(0xff6a6a76);
  static const foreground = Color(0xfff5f5f5);
  static const secondary = Color(0xffa1a1aa);
  static const accent = Color(0xffc8f542);
  static const success = Color(0xff4ade80);
  static const warning = Color(0xfffbbf24);
  static const error = Color(0xfff87171);
  static const temperature = Color(0xfffb923c);
  static const humidity = Color(0xff60a5fa);

  static const gap = 8.0;
  static const inset = 16.0;
  static const sectionGap = 24.0;
  static const radius = BorderRadius.all(Radius.circular(6));
  static const touchTarget = 48.0;
  static const pairedMetricsMinWidth = 320.0;
  static const maxContentWidth = 640.0;
  static const tabularFigures = [FontFeature.tabularFigures()];

  static const label = TextStyle(
    color: secondary,
    fontSize: 13,
    fontWeight: FontWeight.w600,
    letterSpacing: 0.25,
  );

  static const reading = TextStyle(
    color: foreground,
    fontSize: 28,
    fontWeight: FontWeight.w700,
    fontFeatures: tabularFigures,
    height: 1.15,
  );

  static const occupancy = TextStyle(
    color: foreground,
    fontSize: 84,
    fontWeight: FontWeight.w900,
    fontFeatures: tabularFigures,
    letterSpacing: -3,
    height: 1.04,
  );

  static const shape = RoundedRectangleBorder(borderRadius: radius);

  static ThemeData theme() => ThemeData(
    useMaterial3: true,
    colorScheme: const ColorScheme.dark(
      primary: accent,
      onPrimary: canvas,
      primaryContainer: elevated,
      onPrimaryContainer: foreground,
      secondary: secondary,
      onSecondary: canvas,
      secondaryContainer: elevated,
      onSecondaryContainer: foreground,
      surface: surface,
      onSurface: foreground,
      onSurfaceVariant: secondary,
      surfaceContainerLow: surface,
      surfaceContainer: elevated,
      surfaceContainerHigh: elevated,
      surfaceContainerHighest: elevated,
      error: error,
      onError: canvas,
      outline: controlBorder,
      outlineVariant: border,
    ),
    scaffoldBackgroundColor: canvas,
    focusColor: accent.withValues(alpha: 0.22),
    dividerColor: border,
    materialTapTargetSize: MaterialTapTargetSize.padded,
    textTheme: const TextTheme(
      headlineMedium: TextStyle(
        fontSize: 32,
        fontWeight: FontWeight.w800,
        letterSpacing: -0.65,
      ),
      titleLarge: TextStyle(fontSize: 22, fontWeight: FontWeight.w700),
      titleMedium: TextStyle(fontWeight: FontWeight.w700),
    ),
    appBarTheme: const AppBarThemeData(
      backgroundColor: canvas,
      foregroundColor: foreground,
      elevation: 0,
      scrolledUnderElevation: 0,
      surfaceTintColor: Colors.transparent,
      systemOverlayStyle: SystemUiOverlayStyle.light,
      toolbarHeight: 64,
      shape: Border(bottom: BorderSide(color: border)),
    ),
    iconButtonTheme: IconButtonThemeData(
      style: ButtonStyle(
        minimumSize: const WidgetStatePropertyAll(Size.square(touchTarget)),
        shape: const WidgetStatePropertyAll(shape),
        side: WidgetStateProperty.resolveWith(
          (states) => states.contains(WidgetState.focused)
              ? const BorderSide(color: accent, width: 2)
              : BorderSide.none,
        ),
      ),
    ),
    dialogTheme: const DialogThemeData(
      shape: shape,
      backgroundColor: surface,
      surfaceTintColor: Colors.transparent,
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: const Size(64, touchTarget),
        shape: shape,
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(
        minimumSize: const Size(64, touchTarget),
        shape: shape,
      ),
    ),
    inputDecorationTheme: const InputDecorationThemeData(
      filled: true,
      fillColor: elevated,
      labelStyle: TextStyle(color: secondary),
      border: OutlineInputBorder(borderRadius: radius),
      enabledBorder: OutlineInputBorder(
        borderRadius: radius,
        borderSide: BorderSide(color: controlBorder),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: radius,
        borderSide: BorderSide(color: accent, width: 2),
      ),
    ),
  );
}

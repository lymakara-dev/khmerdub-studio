# 13 UI/UX Guidelines

> KhmerDub Studio Engineering Handbook Part 13 of 16

## Purpose

This document defines the visual language, interaction patterns,
accessibility requirements, and user experience principles for KhmerDub
Studio. The application is a professional desktop workstation focused on
AI-powered video localization.

------------------------------------------------------------------------

# Design Principles

-   Desktop-first
-   Fast and predictable
-   Minimize clicks
-   Preserve user context
-   Consistent interactions
-   Progressive disclosure
-   Accessible by default

------------------------------------------------------------------------

# Design Language

The interface should feel closer to:

-   DaVinci Resolve
-   Adobe Media Encoder
-   Visual Studio Code
-   HandBrake

Avoid mobile-inspired layouts.

------------------------------------------------------------------------

# Theme

Support:

-   Light
-   Dark

Every component must work in both themes.

------------------------------------------------------------------------

# Color System

Semantic colors:

-   Primary
-   Secondary
-   Success
-   Warning
-   Error
-   Information
-   Surface
-   Border

Never rely on color alone to communicate state.

------------------------------------------------------------------------

# Typography

Hierarchy:

-   Display
-   Heading
-   Section
-   Body
-   Caption
-   Code

Use consistent spacing and line height.

------------------------------------------------------------------------

# Layout

``` text
+------------------------------------------------------+
| Menu Bar                                             |
+------------------------------------------------------+
| Toolbar                                              |
+----------+-------------------------------------------+
| Sidebar  | Main Workspace                            |
|          |                                           |
|          | Queue / Timeline / Preview                |
|          |                                           |
+----------+-------------------------------------------+
| Status Bar                                           |
+------------------------------------------------------+
```

------------------------------------------------------------------------

# Navigation

Sidebar sections:

-   Dashboard
-   Projects
-   Queue
-   Timeline
-   Transcript
-   Export
-   Logs
-   Settings

Highlight the active page.

------------------------------------------------------------------------

# Dashboard

Display:

-   Recent projects
-   Queue summary
-   System resources
-   AI provider status
-   Recent exports

------------------------------------------------------------------------

# Queue View

Columns:

-   Status
-   Filename
-   Stage
-   Progress
-   Provider
-   Duration
-   ETA
-   Priority

Support:

-   Sort
-   Filter
-   Search
-   Multi-select

------------------------------------------------------------------------

# Timeline

Tracks:

-   Video
-   Original audio
-   Khmer audio
-   Subtitle
-   Speaker regions

Support:

-   Zoom
-   Snap
-   Playhead
-   Keyboard shortcuts

------------------------------------------------------------------------

# Transcript Editor

Columns:

-   Timestamp
-   Speaker
-   Original text
-   Khmer text
-   Confidence

Inline editing with autosave.

------------------------------------------------------------------------

# Settings

Categories:

-   General
-   Appearance
-   Providers
-   Queue
-   Rendering
-   Keyboard
-   Advanced

Changes should validate immediately.

------------------------------------------------------------------------

# Notifications

Types:

-   Success
-   Warning
-   Error
-   Progress

Do not interrupt active editing unless necessary.

------------------------------------------------------------------------

# Dialogs

Use dialogs only for:

-   Confirmation
-   Dangerous actions
-   File selection
-   Critical errors

Prefer inline interactions elsewhere.

------------------------------------------------------------------------

# Loading States

Use:

-   Skeletons
-   Progress bars
-   Spinners for short operations

Always communicate background work.

------------------------------------------------------------------------

# Empty States

Provide:

-   Explanation
-   Next action
-   Import shortcut

Never show empty screens without guidance.

------------------------------------------------------------------------

# Keyboard Shortcuts

Examples:

-   Ctrl+O: Open Project
-   Ctrl+S: Save
-   Ctrl+I: Import Videos
-   Space: Play/Pause
-   Delete: Remove Job
-   Ctrl+Z: Undo
-   Ctrl+Shift+Z: Redo

Allow customization.

------------------------------------------------------------------------

# Accessibility

Requirements:

-   Keyboard navigation
-   Focus indicators
-   Screen reader labels
-   Adjustable font scale
-   High contrast support

Target WCAG 2.2 AA where practical.

------------------------------------------------------------------------

# Responsive Behavior

Optimize for:

-   1920×1080
-   2560×1440
-   4K displays

Support window resizing without layout breaks.

------------------------------------------------------------------------

# Performance

-   Virtualize long lists
-   Lazy-load heavy pages
-   Cache thumbnails
-   Avoid unnecessary re-renders

Maintain a responsive interface during background processing.

------------------------------------------------------------------------

# Error Experience

Every error should include:

-   What happened
-   Why it happened (if known)
-   Recovery action

Offer Retry when applicable.

------------------------------------------------------------------------

# Review Checklist

-   Consistent spacing
-   Accessible controls
-   Keyboard support
-   Loading states
-   Empty states
-   Error states
-   Dark mode verified
-   Documentation updated

This document establishes the UX standards for every screen and
interaction in KhmerDub Studio.

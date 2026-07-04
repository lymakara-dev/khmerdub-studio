# 21 UI Component Specification

> KhmerDub Studio Engineering Handbook Part 21 (Extended)

## Purpose

This document defines every major desktop screen, reusable component,
interaction pattern, and UI state. Components should be composable,
reusable, and independent of AI providers.

------------------------------------------------------------------------

# Design System

Component layers:

``` text
Pages
   ↓
Feature Components
   ↓
Shared Components
   ↓
Primitive Components
```

------------------------------------------------------------------------

# Application Shell

``` text
+------------------------------------------------------+
| Menu Bar                                             |
+------------------------------------------------------+
| Toolbar                                              |
+----------+-------------------------------------------+
| Sidebar  | Workspace                                 |
+----------+-------------------------------------------+
| Status Bar                                           |
+------------------------------------------------------+
```

Persistent elements:

-   Menu Bar
-   Toolbar
-   Sidebar
-   Status Bar

------------------------------------------------------------------------

# Pages

## Dashboard

Widgets:

-   Recent Projects
-   Queue Summary
-   GPU Usage
-   CPU Usage
-   Provider Health
-   Recent Exports

------------------------------------------------------------------------

## Project Library

Features:

-   Grid/List view
-   Search
-   Sort
-   Tags
-   Create
-   Delete
-   Duplicate

------------------------------------------------------------------------

## Queue

Columns:

-   Status
-   File Name
-   Stage
-   Progress
-   Provider
-   Duration
-   ETA
-   Priority

Actions:

-   Pause
-   Resume
-   Retry
-   Cancel
-   Reorder

------------------------------------------------------------------------

## Video Preview

Panels:

-   Video Player
-   Waveform
-   Timeline
-   Metadata
-   Subtitle Preview

Controls:

-   Play
-   Pause
-   Frame Step
-   Speed
-   Loop

------------------------------------------------------------------------

## Transcript Editor

Columns:

-   Time
-   Speaker
-   Source
-   Khmer
-   Confidence

Actions:

-   Edit
-   Approve
-   Restore
-   Search
-   Replace

------------------------------------------------------------------------

## Timeline

Tracks:

-   Video
-   Original Audio
-   Khmer Audio
-   Subtitle
-   Speaker Regions

Features:

-   Zoom
-   Snap
-   Drag
-   Split
-   Merge
-   Context Menu

------------------------------------------------------------------------

## Export

Options:

-   Format
-   Resolution
-   Encoder
-   Bitrate
-   Subtitle Mode
-   Output Folder

------------------------------------------------------------------------

## Settings

Tabs:

-   General
-   Appearance
-   Providers
-   Queue
-   Rendering
-   Advanced

------------------------------------------------------------------------

# Shared Components

-   AppSidebar
-   AppToolbar
-   StatusBar
-   SearchBar
-   ProgressBar
-   JobCard
-   QueueTable
-   TimelineTrack
-   VideoPlayer
-   WaveformViewer
-   SpeakerBadge
-   ProviderBadge
-   MetricCard
-   EmptyState
-   ErrorBanner

------------------------------------------------------------------------

# Dialogs

-   Create Project
-   Import Videos
-   Confirm Delete
-   Provider Test
-   Export Wizard
-   Recovery Dialog

------------------------------------------------------------------------

# Notifications

Types:

-   Success
-   Warning
-   Error
-   Progress
-   Background Task

Queue notifications automatically expire unless actionable.

------------------------------------------------------------------------

# Icons

Use a single icon library.

Icons should communicate:

-   Queue
-   Render
-   Export
-   Provider
-   Settings
-   Success
-   Failure

------------------------------------------------------------------------

# Loading States

Use:

-   Skeleton loaders
-   Progress indicators
-   Placeholder thumbnails

Avoid blank screens.

------------------------------------------------------------------------

# Empty States

Every empty page provides:

-   Explanation
-   Primary action
-   Documentation link (future)

------------------------------------------------------------------------

# Keyboard Shortcuts

Core:

-   Ctrl+N
-   Ctrl+O
-   Ctrl+S
-   Ctrl+I
-   Space
-   Delete
-   Ctrl+Z
-   Ctrl+Shift+Z

Display shortcuts in menus.

------------------------------------------------------------------------

# Component State

Every interactive component supports:

-   Default
-   Hover
-   Focus
-   Active
-   Disabled
-   Loading
-   Error

------------------------------------------------------------------------

# Accessibility

Requirements:

-   Keyboard navigation
-   Visible focus
-   ARIA labels
-   Color contrast
-   Screen reader support

------------------------------------------------------------------------

# Performance

-   Virtualized tables
-   Lazy-loaded routes
-   Memoized heavy components
-   Cached thumbnails
-   Incremental rendering

------------------------------------------------------------------------

# Testing

Each component requires:

-   Render test
-   Interaction test
-   Accessibility test
-   Snapshot where appropriate

------------------------------------------------------------------------

# Review Checklist

-   Responsive
-   Accessible
-   Typed props
-   Documented
-   Tested
-   Theme compatible
-   No business logic inside presentation components

This specification defines the canonical UI component library for
KhmerDub Studio.

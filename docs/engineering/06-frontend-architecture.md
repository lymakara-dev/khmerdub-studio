# 06 Frontend Architecture

> KhmerDub Studio Engineering Handbook Part 6 of 16

## Purpose

This document defines the desktop frontend architecture. The frontend is
responsible for user interaction, project management, visualization, and
communication with the backend. All AI execution happens in the backend.

------------------------------------------------------------------------

# Technology Stack

-   Electron
-   React
-   TypeScript
-   Vite
-   Tailwind CSS
-   shadcn/ui
-   React Router
-   TanStack Query
-   Zustand
-   Zod

------------------------------------------------------------------------

# Design Principles

-   Desktop-first experience
-   Fast startup
-   Responsive UI
-   Keyboard shortcuts
-   Accessible components
-   Clear separation between UI and business logic

------------------------------------------------------------------------

# High-level Architecture

``` text
Electron Shell
      │
React Application
      │
Feature Modules
      │
Services
      │
IPC Client
      │
Backend API
```

------------------------------------------------------------------------

# Folder Structure

``` text
frontend/
└── src/
    ├── app/
    ├── pages/
    ├── layouts/
    ├── components/
    ├── features/
    ├── hooks/
    ├── services/
    ├── store/
    ├── types/
    ├── utils/
    └── styles/
```

------------------------------------------------------------------------

# Layout

``` text
+------------------------------------------------------+
| Top Bar                                              |
+---------+--------------------------------------------+
| Sidebar | Main Workspace                             |
|         |                                            |
|         | Queue / Timeline / Editor / Settings       |
|         |                                            |
+---------+--------------------------------------------+
| Status Bar                                           |
+------------------------------------------------------+
```

------------------------------------------------------------------------

# Primary Pages

-   Dashboard
-   Queue
-   Project Library
-   Video Preview
-   Transcript Editor
-   Translation Editor
-   Timeline
-   Render
-   Settings
-   Logs
-   About

------------------------------------------------------------------------

# Feature Modules

Each feature owns:

``` text
feature/
├── components/
├── hooks/
├── services/
├── types.ts
└── index.ts
```

Avoid cross-feature imports.

------------------------------------------------------------------------

# State Management

Use Zustand for application state.

Global state includes:

-   Active project
-   Queue status
-   Theme
-   User settings
-   Current job
-   Notifications

Server state uses TanStack Query.

------------------------------------------------------------------------

# IPC Layer

The frontend never calls Python directly.

``` text
Component
   ↓
Service
   ↓
IPC Client
   ↓
Electron Main
   ↓
Backend
```

Expose typed IPC methods only.

------------------------------------------------------------------------

# Component Rules

Components should:

-   Receive typed props
-   Avoid business logic
-   Be reusable
-   Stay under 300 lines

Complex workflows belong in hooks or services.

------------------------------------------------------------------------

# Styling

-   Tailwind CSS
-   Design tokens
-   Light and dark themes
-   Consistent spacing
-   Responsive desktop layouts

No inline styles except for dynamic calculations.

------------------------------------------------------------------------

# Navigation

Sidebar:

-   Dashboard
-   Queue
-   Projects
-   Timeline
-   Export
-   Settings
-   Logs

Remember last opened page.

------------------------------------------------------------------------

# Forms

Validate with Zod.

Show inline validation messages.

Disable submit during pending operations.

------------------------------------------------------------------------

# Notifications

Types:

-   Success
-   Warning
-   Error
-   Progress

Long-running jobs display progress notifications.

------------------------------------------------------------------------

# Progress Reporting

Every queued job shows:

-   Stage
-   Percentage
-   Elapsed time
-   Estimated remaining time
-   Provider
-   Retry count

Updates arrive through IPC events.

------------------------------------------------------------------------

# Timeline View

Displays:

-   Video track
-   Original audio
-   Khmer audio
-   Subtitle regions
-   Speaker segments

Support zoom and frame-accurate seeking.

------------------------------------------------------------------------

# Transcript Editor

Columns:

-   Timestamp
-   Original text
-   Khmer translation
-   Speaker
-   Status

Users may edit translations before speech synthesis.

------------------------------------------------------------------------

# Accessibility

-   Keyboard navigation
-   High-contrast support
-   Screen reader labels
-   Focus indicators
-   Adjustable font scaling

------------------------------------------------------------------------

# Performance

-   Virtualize long lists.
-   Lazy-load routes.
-   Memoize expensive components.
-   Avoid unnecessary re-renders.
-   Stream progress updates.

------------------------------------------------------------------------

# Error Handling

Show friendly messages.

Provide retry actions when possible.

Never expose stack traces in the UI.

------------------------------------------------------------------------

# Testing

Required:

-   Component tests
-   Feature tests
-   End-to-end desktop workflows

Mock IPC during frontend tests.

------------------------------------------------------------------------

# Review Checklist

-   Responsive layout
-   Typed interfaces
-   Accessible controls
-   No direct backend calls
-   Loading states
-   Error states
-   Documentation updated

This document defines the frontend architecture and implementation
standards for KhmerDub Studio.

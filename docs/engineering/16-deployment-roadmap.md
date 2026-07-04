# 16 Deployment & Roadmap

> KhmerDub Studio Engineering Handbook Part 16 of 16

## Purpose

This document defines the release process, deployment strategy,
long-term roadmap, and project governance for KhmerDub Studio.

------------------------------------------------------------------------

# Release Goals

-   Reliable desktop releases
-   Reproducible builds
-   Safe upgrades
-   Backward-compatible project files
-   Automated quality checks

------------------------------------------------------------------------

# Supported Platforms

Current:

-   Ubuntu 25+
-   Windows 11

Planned:

-   macOS (Apple Silicon)

------------------------------------------------------------------------

# Packaging

Desktop packages:

-   AppImage
-   deb
-   rpm
-   Windows Installer
-   Portable Windows ZIP

Future:

-   macOS DMG

Electron Builder manages packaging.

------------------------------------------------------------------------

# Build Profiles

Development

-   Debug logging
-   Source maps
-   Mock providers allowed

Staging

-   Production optimizations
-   Test providers
-   Release candidate validation

Production

-   Optimized bundles
-   Code signing where available
-   Update metadata
-   No debug features

------------------------------------------------------------------------

# Build Pipeline

``` text
Lint
 ↓
Unit Tests
 ↓
Integration Tests
 ↓
Frontend Build
 ↓
Backend Validation
 ↓
Package Desktop App
 ↓
Smoke Tests
 ↓
Release Artifact
```

------------------------------------------------------------------------

# Versioning

Use Semantic Versioning.

Examples:

-   1.0.0
-   1.1.0
-   1.1.2
-   2.0.0

Major:

Breaking changes

Minor:

New functionality

Patch:

Bug fixes

------------------------------------------------------------------------

# Release Workflow

1.  Freeze features
2.  Run CI
3.  Execute manual QA
4.  Build release
5.  Publish artifacts
6.  Tag Git release
7.  Publish release notes

------------------------------------------------------------------------

# Auto Updates

Requirements:

-   User consent
-   Signed metadata
-   Rollback support
-   Delta updates when possible

Users may disable automatic updates.

------------------------------------------------------------------------

# Project File Compatibility

Project files should contain:

-   Format version
-   Schema version
-   Application version

Support migration on newer releases.

------------------------------------------------------------------------

# Backup Strategy

Before migrations:

-   Create automatic backup
-   Verify integrity
-   Restore on failure

------------------------------------------------------------------------

# Configuration Migration

When settings change:

-   Detect old schema
-   Migrate automatically
-   Preserve user preferences

------------------------------------------------------------------------

# CI/CD

Pipeline should perform:

-   Formatting
-   Linting
-   Unit tests
-   Integration tests
-   Build validation
-   Package validation
-   Security scanning

Reject failing builds.

------------------------------------------------------------------------

# Documentation

Every release updates:

-   CHANGELOG
-   README
-   Migration guide
-   User documentation
-   Engineering handbook

------------------------------------------------------------------------

# Plugin SDK Roadmap

Version 1

-   Speech providers
-   Translation providers
-   TTS providers

Version 2

-   Timeline extensions
-   Custom exporters
-   Workflow automation

Version 3

-   Marketplace
-   Plugin signing
-   Remote plugins

------------------------------------------------------------------------

# AI Roadmap

Version 1

-   Faster-Whisper
-   Ollama
-   ElevenLabs
-   Gemini

Version 2

-   Voice cloning
-   Lip synchronization
-   Emotion-aware speech

Version 3

-   Automatic glossary
-   Team collaboration
-   Cloud rendering

------------------------------------------------------------------------

# Product Roadmap

## Version 1.0

-   Batch queue
-   Khmer translation
-   TTS
-   Timeline
-   Export

## Version 1.5

-   Glossaries
-   Voice profiles
-   Translation review tools

## Version 2.0

-   Collaboration
-   Plugin SDK
-   Remote workers

## Version 3.0

-   Distributed rendering
-   AI-assisted editing
-   Enterprise deployment

------------------------------------------------------------------------

# Governance

Engineering decisions should:

-   Be documented
-   Be reviewed
-   Preserve architecture
-   Avoid unnecessary complexity

Architecture changes require an Architecture Decision Record (ADR).

------------------------------------------------------------------------

# Maintenance

Regular tasks:

-   Update dependencies
-   Refresh AI models
-   Benchmark performance
-   Review security advisories
-   Archive obsolete code

------------------------------------------------------------------------

# Success Metrics

-   Stable processing of 100+ queued videos
-   Reliable resume after restart
-   Natural Khmer speech
-   Responsive desktop UI
-   High crash recovery rate
-   Consistent release cadence

------------------------------------------------------------------------

# Final Review Checklist

-   Build succeeds
-   Tests pass
-   Packages generated
-   Documentation updated
-   Changelog published
-   Release tagged
-   Backups verified

This document concludes the KhmerDub Studio Engineering Handbook.
Together, Parts 1--16 define the architectural, operational, and
engineering standards for building, maintaining, and evolving the
application.

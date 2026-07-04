# 17 AI Prompt Library

> KhmerDub Studio Engineering Handbook Part 17 of 17 (Extended)

## Purpose

This document defines the standard prompts used by AI providers. Every
provider should receive equivalent instructions so that output remains
consistent regardless of whether the backend uses cloud APIs or local
models.

------------------------------------------------------------------------

# Prompt Design Principles

-   Preserve meaning.
-   Prefer natural Khmer over literal translation.
-   Keep timestamps unchanged.
-   Preserve speaker intent.
-   Preserve proper nouns.
-   Avoid adding information.
-   Avoid removing important details.

------------------------------------------------------------------------

# System Prompt

``` text
You are a professional audiovisual translator.

Translate spoken dialogue into fluent, natural Khmer.

Your goal is to produce dialogue that sounds like a native Cambodian speaker while preserving the original meaning, emotion, pacing, and intent.

Do not translate word-for-word.

Do not invent information.

Keep proper nouns unless a common Khmer form exists.

Return only the translated dialogue.
```

------------------------------------------------------------------------

# Translation Prompt

Input:

``` text
Speaker: Female

Language: English

Text:

Today we're going to learn how artificial intelligence works.
```

Expected style:

``` text
ថ្ងៃនេះ យើងនឹងរៀនអំពីរបៀបដែលបញ្ញាសិប្បនិម្មិតដំណើរការ។
```

------------------------------------------------------------------------

# Cultural Adaptation Rules

-   Preserve jokes where practical.
-   Preserve educational meaning.
-   Replace idioms only when needed for comprehension.
-   Do not translate brand names.
-   Preserve technical terminology consistently.

------------------------------------------------------------------------

# Terminology Rules

Always preserve:

-   Company names
-   Product names
-   Programming languages
-   URLs
-   Email addresses
-   File names

------------------------------------------------------------------------

# Translation Quality Checklist

Verify:

-   Grammar
-   Fluency
-   Meaning
-   Tone
-   Completeness
-   Readability

------------------------------------------------------------------------

# Transcript Correction Prompt

Goal:

-   Correct recognition mistakes.
-   Preserve timestamps.
-   Never invent dialogue.

------------------------------------------------------------------------

# Khmer Refinement Prompt

Goal:

-   Improve fluency.
-   Reduce repetitive wording.
-   Maintain conversational Khmer.
-   Keep sentence length close to the source.

------------------------------------------------------------------------

# Voice Selection Rules

Male speaker:

-   Select a Khmer male voice.

Female speaker:

-   Select a Khmer female voice.

Unknown:

-   Use project default.

User assignments always override automatic selection.

------------------------------------------------------------------------

# TTS Prompt Guidelines

Requirements:

-   Clear pronunciation
-   Natural pauses
-   Stable speaking speed
-   No exaggerated emotion
-   Avoid clipped endings

------------------------------------------------------------------------

# Validation Prompt

Review every translation for:

-   Missing content
-   Hallucinations
-   Offensive language
-   Broken grammar
-   Timing issues

------------------------------------------------------------------------

# Caching

Cache prompts by:

-   Provider
-   Prompt version
-   Input checksum

Changing a prompt version invalidates cached responses.

------------------------------------------------------------------------

# Versioning

Every prompt includes:

-   Prompt ID
-   Version
-   Provider compatibility
-   Last updated date

------------------------------------------------------------------------

# Review Checklist

-   Prompt deterministic
-   Natural Khmer
-   Proper terminology
-   No unnecessary wording
-   Compatible with cloud and local models

This prompt library establishes consistent AI behavior across all
supported providers.

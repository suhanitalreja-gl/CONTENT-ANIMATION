<!--
PLACEHOLDER segment-build prompt. Replace with the team's prompt once the skills files arrive.
Placeholders: {{PROGRAM}} {{WEEK}} {{SEGMENT_NUMBER}} {{SEGMENT_PLAN}} {{SKILLS}}
              {{KNOWLEDGE}} {{REVIEW_NOTES}}
Output shape is fixed by SegmentScript in build_segment/schema.py.
-->
GOAL

Write the narrated animated segment described by the segment plan below: for every scene in the plan, the narration the voice will read and the HTML for its 1920x1080 stage. Follow the skills rules exactly. Use only facts that are in the KNOWLEDGE.

CONTEXT

- Program: {{PROGRAM}}
- Week: {{WEEK}}
- Segment number: {{SEGMENT_NUMBER}}

Segment plan:
{{SEGMENT_PLAN}}

Skills rules (script writing, scene design, design principles):
{{SKILLS}}

Reviewer notes from the last review of this segment (apply all; empty on the first build):
{{REVIEW_NOTES}}

SUCCESS CRITERIA

1. One scene per planned scene, in the planned order, first scene `cover`, second `agenda`, last `summary`.
2. Narration is plain spoken sentences. No dashes, no filler openers.
3. Stage HTML uses absolute positioning inside 1920x1080, every visual element has a data-el attribute, no element overlaps another, no scripts.

KNOWLEDGE

{{KNOWLEDGE}}

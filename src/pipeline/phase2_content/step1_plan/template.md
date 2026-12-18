<!--
PLACEHOLDER segment-planning prompt. Replace with the team's prompt; the segmentation
rules (how many segments, how topics are split, scene kinds, lengths) belong here.
Placeholders: {{PROGRAM}} {{WEEK}} {{LEARNING_OUTCOMES}} {{CONCEPTUAL_TOPICS}} {{TOOLS}}
              {{SEED_MATERIAL}} {{KNOWLEDGE}} {{REVIEW_NOTES}}
The output shape is fixed by the SegmentPlan schema in core/state.py.
-->
GOAL

Plan the video segments for this week from the KNOWLEDGE below. A segment is one topic the week covers. For each segment give its title, goal, topics, the learning outcomes it serves, an ordered scene list (one visual idea per scene, each with a scene kind), and an estimated runtime.

CONTEXT

- Program: {{PROGRAM}}
- Week: {{WEEK}}
- Learning outcomes: {{LEARNING_OUTCOMES}}
- Conceptual topics: {{CONCEPTUAL_TOPICS}}
- Tools used this week: {{TOOLS}}
- Seed material (program-wide rules to follow): {{SEED_MATERIAL}}

Reviewer notes on earlier versions of this plan (apply all of them; empty on the first pass):
{{REVIEW_NOTES}}

KNOWLEDGE

{{KNOWLEDGE}}

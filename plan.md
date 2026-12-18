so i want to build a pipeline repo and use functional programming(dont go too deep into the oops portion) functions and classes are enough
i want the workflow to use langraph and state management through it should happen and i also want the logs for failures to be recorded with timestamps

the stages are as follows
PHASE 1
1. we need to input an excel file with all the contxt about the program we are building, this is the context you will be getting from the exce file
- Week: {{WEEK NUMBER AND NAME}}
- Learning outcomes: {{LEARNING OUTCOMES}}
- Conceptual topics: {{CONCEPTUAL TOPICS}}
- Tools used this week: {{TOOLS}}
- Seed material: {{SEED MATERIAL}}
- Today: {{TODAY}}
- Product window: {{PRODUCT WINDOW, default six months}}
2. it will produce a prompt with these details filled out for the research the goal of this prompt would be that we input this prompt into diff llms and then it produces a research brief named
we will do api calls to openai, grok and claude for this and paste their researches on the docs created 
3. then we give a reconcilation prompt which reconciles all 3 of those research briefs and that reconcilation plan will contain combined info from all of the 3 briefs we are gonna call it the KNOWLEDGE
4. we also want to include a CICD workflow in the KNOWLEDGE, which has a cron job scheduled which will update the knowledge incase anything changes; a simple CICD workflow something like github action 

PHASE 2
1. now we combine the KNOWLEDGE with a prompt and create segments plans, segments are basically we topics we want to cover throughout
2. there will be a gate 1 for review here -  where we will be reviweing the plan created and how the segments are bifurcated
3. then we will create an animated html file for the each segment 
4. we have a skills files where we have rules described for each of the work like script writing, how scene should look like all the design principles
5. next we actually create html file with srt and script files for each of the segment


we want to follow a modular approach for the repo - and also split this into segments and states not dump everything in a single folder just because they are of same file types.


refer to PIPELINE.md which is our previous version of the pipeline but dont get influenced by it use it for reference only



answers
1. python latest stable version, use pip
2. pydantic
5. yes one row per week with the same headings like week, learning outcome....
6.seed material is basically something like prompt template that is to be followed across a program like GCS or TCs
7. one run per week
8. program_name/week-no.-name/
3. we will give
4. program_name/week-no.-name/research/research-brief-*
9.local md files
18.deep research , cost cap of 1$ for each run
19. gpt - 6 sol ; gemini - carbon 4 ; claude - opus5.5
20.added
21. continue with the 2
23.open ai - 6 sol
24. yes 7 section format for now , eventually we will replace with newer ones
10. GitHub Actions workflow file in the repo
11. cron job for thrice a week 
12. open a pr for review
13. flag and propse rebuild via pr for review
14. one for the whole 
15. yes
16. terminal
17. json , yes, both, yes retry upto 5 times
22. we will add once the skeleton is ready
25. that will be mentioned in the prompt like mentioned in phase 2 point 1
26. clarify this question
27. yes its in scope
28. fixed template
29. yes for both




answers -2

1. gemini not grok - carbon 4 gemini
2. 1$ for each research call ; gather whatever it was able to produce
3. 26. the same step
4. excel file
5. MWF
6. edge tts
7. yes we will provide
8. scene order, narration rules, subtitle length, visual overlap for now add these and we will update once skills arrive
9. open ai 6 sol does segment plan as well as create the html files
10. i'll do that



answers -3
1. gpt-6.2-sol, gemini-4-carbon
2. a
3. yep
4. we can provide that
5. morning 9 am ist
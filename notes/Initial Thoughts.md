# Initial Thoughts

Right, so My first overall thoughts is this is similar to what I did from my summer internship, and I think a lot of knowledge may help with this:

Below are some further thoughts per task, 

## Task 1

Okay, so I know that there are many AI models around that do this exact job to varying levels of accuracy, with them being split either locally or API based, now my initial thought is that for this, we are going to run it locally mainly because I Don't have funds to run a API (I know models such as Elevenlabs ones are very good at this), the benefit of locally run models is we can in theory tune them but this may provide limited results for the time, also im in the priviledged position to have a laptop that has a GPU in it that might speed something up. 

In terms of the WER, from my experience, I know the common mistakes that these transcription models fall into are (Addition (ADD), Deletion (DEL), substitution (SUB), Numbers (NUM)), But if we ran the errors just on those it would be higher than what I believe is reality. This is because substitutions of words can ultimately not change the meaning of the transcript, and thus have no further effect, or they might have a large effect, so Im Thinking we run alongside a "Criticality" measure aswell, in which for example a changing of a technical number said (e.g "pressure of 15", when what was said was "pressure of 50" would be of a high Criticality (something like C3, need to work on this grading if we move forward with this method) NUM error)

The diarisation, as far as im aware, im yet to look at the dataset, its often called by a flag for each subtile/line in a JSON format noting the speaker, so a simple checking against those would work. 

possible pitfalls / errors / open questions?

- Filler words such as: "umm" "ahh" are going to clog up the transcript, (are they in the AMI transcript?)
- Depends on the model we use and its output but, if there is an addition/ deletion of a word, does it cause a cascade effect on WER as each word is one further down?
- join words split by "-" (e.g forty-one) may appear as one word in the AMI transcript but multiple in the model transcript.



#### Criticality / WER Grading

When It comes to grading the results to work out WER, my proposed approach is to run a claude agent that is trained using a random samples of the errors given to the user to grade manually, then it can scale and grade the remain ones. also it can therefor be added to the pipeline which gives the opportunity to flag error but future possibility.

##### Error Types:

- Addition (ADD): When a word is not present in AMI transcript but in model transcript

- Deletion (DEL): When a word is present in AMI transcript but not in model transcript

- Substitution (SUB): When a word is replaced in the model transcript by one different to that in the AMI transcript

- Number (NUM): When a number comes back incorrect / in a different format to that of 

##### Criticality measures

- CO: No effect on sentence meaning (), essentially cosmetic change

- C1: Minor change but no effect on ultimate meaning 

- C2: Major change resulting in drastic change in meaning that can result in issues further up the pipeline.


## Session 2
So Took some time away to think a bit more, and my thoughts are possibly hold on the grading, only because when i think about the outcome of this project and with the time constraints, the benefit it gives of realistically a more accurate WER and where the differences are has diminishing returns. So my current thoughts are we keep the types, as it is easy to work out and has a little bit more info, but possibly hold and use that WER that gave the initial 28%, that also means we can hopefully run another couple of transcription models to see which one does the best, with the improvements that could be done with a longer time constraint being a further refined WER model and more models to compare. This also might need a restructure of the outputs im thinking a folder per meeting aswell for ease and readability. 

Then I was also thinking about Task 2, from the comparison JSON, the layout seems clear to me, we have the screenshots from the meetings as jpgs, with the names being the timestamps, and we already have the timestamps of each block so it makes sense to link them easily with that, but also at some point we will have to run some OCR models, which again im thinking we should compare a couple options to see which is best and again easiest to work with in time frame, possibly building another JSON with the file name for each slide and the text, 

And then again thinking about the final pipeline, My thinking is the pipeline we input the recording and slide folders which then would go through the transcription model, then have the slides which have been through the OCR process that we will choose, combining into one JSON, with flags for if one of the utterances we will work out later is detected?

Thoughts on all these, this is what im invisioning right now but open to other options.
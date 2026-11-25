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
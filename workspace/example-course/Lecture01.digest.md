# Models: Introduction

Source: Lecture01.clean.vtt · Lecture01.pdf · generated 2026-12-13 · v0.1

Opening of Neuromatch Academy's Week 1, Day 1 intro lecture (Gunnar Blohm), first seven
minutes only: the course outline, why models matter for science, and the first of three
example models, cosine tuning. The clip ends as the cosine-tuning equation is explained.

## Welcome and course outline

Gunnar Blohm (co-founder and co-organiser of Neuromatch Academy, founder of CoSMo, professor
at Queen's University, Canada; studies sensorimotor control) opens a three-week programme on
modelling and model-based data analysis.

Science advances through the interplay of experiments, data analysis and modelling; the
academy covers the last two (slide 3 shows the full timetable). Before looking at what
specific models can do, you need to know what models are and how to build one, so:

- Week 1: what models are and how to model (days 1–2), model fitting (day 3), machine learning
  (day 4), high-dimensional data (day 5).
- Week 2: the central models and approaches that span much of systems neuroscience.
- Week 3: biological and artificial neural networks, and how to get causal insight.

Today: what models are, the types of model, and what they can do for us.

## Why models are helpful

- **Knowledge synthesis.** A model compresses a large body of findings into a small, compact
  description.
- **Exposing hidden assumptions, hypotheses and unknowns.** Once you quantify a model and
  write down the mathematics, you often find you need facts that are not available or that
  you had not thought of.
- **Mechanistic insight.** A main reason to model: some things cannot be measured, but can be
  inferred if the model captures the mechanism underlying the data.
- **Retrieving latent information.** Information not directly present in the data can
  potentially be extracted with a model (an example is promised for later).
- **Testbed for medical interventions.** With a working model of the brain you can apply a
  medically interesting manipulation and ask what it does.
- **Designing useful experiments.** Quantitative predictions let you run only the experiments
  that matter — those that test a model's predictions or decide between hypotheses or
  competing models — instead of ones driven by inspiration or "mood of the day". This
  matters most when animals give their lives for the experiment.
- **Inspiring technology and applications.** Neural networks, as the name says, were at least
  roughly inspired by how the brain works (another example is promised).

## Three example models

The lecture will walk through three very different models and then return to the list above
to see which advantages each one has: the popular cosine tuning model of neural activity, the
Hodgkin–Huxley model of single-neuron spike generation (Nobel Prize), and the currently
fashionable reinforcement learning model.

## Cosine tuning

Cosine tuning is an often-observed spatial response profile: a neuron's response to a
stimulus or movement direction is well approximated by a cosine function.

The example data (slide 6) come from a monkey making five repeated movements in each of eight
directions from a central starting point, while a pyramidal cell in primary motor cortex is
recorded. In the raster plots each line is one movement and each tick one action potential;
the vertical bar marks movement onset. Around onset the neuron ranges from highly active to
silent depending on direction.

Plot the average spike rate against movement direction and one equation describes it: take
the firing rate f at movement direction s, subtract the baseline rate f0, and divide by the
neuron's maximum firing rate. That normalised rate follows a cosine across directions,
peaking at the neuron's preferred direction sp:

(f(s) − f0) / fmax = cos(s − sp)

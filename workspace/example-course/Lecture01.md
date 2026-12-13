# Models: Introduction

## Welcome

Welcome to Neuromatch Academy! We have prepared for you a very exciting program for the next three weeks, during which you will learn about state-of-the-art approaches to modelling and model-based data analyses. My name is Gunnar Blohm. I'm a co-founder and co-organiser of Neuromatch Academy and a founder of CoSMo. I'm a professor at Queen's University in Canada and I study sensorimotor control in my lab. And in my spare time, I'm also big time into brewing beer.

## Experiments, data analysis and models

Scientific progress is made through an interplay of experiments, data analysis and modelling. Neuromatch Academy is all about data analysis and models. And before we can fully dive into what specific models can do for us, we first need to understand a little bit more what models are and how we go about modelling.

These will be the topics of the first two days during which we will slowly introduce you to models. That will be followed by model fitting on day three, how machine learning can help us on day four and how you can do all this when you have high dimensional data on day five. Then in the second week, we will dive much more into crucial models and approaches that span much of systems neuroscience. And in the third week, we will cover biological and artificial neural networks, as well as how we can get causal insight.

So today, we'll talk about what models are, different types of models and what they can do for us.

## Why models are helpful

So why are models so helpful for scientific progress? Well, they can do many different things for us. For example, they can synthesize knowledge. In other words, they can summarize a large body of findings into a rather small, compact description, which is the model.

They allow us to identify hidden assumptions, hypotheses, unknowns. In fact, once we have to start modeling, once we think about quantifying our models and writing down the mathematics, very often we come across findings or facts that we need that are not available or that we haven't thought of.

Models can provide mechanistic insights. That is one of the main reasons why we might want to have models is that we cannot measure certain things, but we can infer them if we can capture a mechanism that the data underlies, for example.

We can retrieve latent information. So latent information is information that is not directly present in the data. But with a model, we could potentially extract such latent information. And I will show you an example in a bit about this.

Models can be a testbed for medical interventions. If you have a working model of the brain and you can somehow manipulate that in a way that is interesting for medicine, then you can ask essentially what this manipulation does to the brain.

Models allow us to design useful experiments, for example, by making quantitative predictions. And this can be particularly important if these experiments involve animals that sacrifice their lives for us. So instead of doing arbitrary experiments that follow simply our inspiration or mood of the day, we can focus on only conducting the important experiments that make meaningful predictions for our models or experiments that allow us to test between different hypotheses or between different proposed models.

Finally, models can inspire new technologies or applications. And again, I will show you an example about that. But there is the whole field of neural networks, for example, as the name already indicates, that has been inspired by, at least roughly inspired by how the brain works.

## Three example models

Okay, so specifically, let's look at three different models. So first, let's look at the popular cosine tuning model of neural activity. The famous Hodgkin-Huxley model of single neuron spike generation, for which they got the Nobel Prize, and the very fashionable reinforcement learning model. And that should give you a bit of an idea. At the end, we'll come back to the list of advantages and for different models. So that should give you a bit of an idea what different models can potentially do for us and why they're useful.

## Cosine tuning

So here we go. Cosine tuning refers to a often observed spatial response profile of neurons with respect to a stimulus or a movement that can be well approximated by a cosine function. Here, for example, we have five repeated movements of a monkey. She moves in each of the eight movement directions from a central starting point. The neural activity recorded from a primary motor cortex pyramidal cell is shown as a raster plot. Each line corresponds to one movement instance, and each tick represents one action potential. Around the movement onset time, denoted by the vertical bar, this neuron's activity is modulated from either highly active to silent, depending on the movement direction.

So you can plot the average rate of spiking as a function of movement direction, and this is well described by a simple model containing only one equation.

And this is the equation. The equation takes the firing rate f as a function of the movement direction s, subtracts the baseline firing rate f0, and divides that difference by the maximum firing rate of that particular neuron. So now you have a normalized firing rate, and that across the different stimulus, the different movement direction is well approximated by a cosine function that peaks at this neuron's preferred movement direction sp.

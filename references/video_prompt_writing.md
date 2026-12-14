# Writing prompts for AI video models

General notes that work across most text-to-video and image-to-video models. Each model has its own quirks, so test.

## One prompt = one shot

A video model generates one continuous shot. Do not describe cuts or several scenes in one prompt.
Describe one subject, one main action, one camera move. Typical clip length is 4–10 seconds.

## Prompt order

Write in this order: subject → action → setting → camera (shot size + movement) → lighting → style → mood.
Example: "A young barista with short dark hair and a green apron pours steamed milk into a white cup,
forming a leaf pattern, on a wooden counter in a small sunny café. Close up, slow dolly in.
Soft morning window light from the left. Cinematic, shallow depth of field, 35mm film look. Calm, cosy mood."

## Be concrete

Replace vague words with visible things. Not "a beautiful drink" but "an iced latte in a tall clear glass,
condensation drops on the glass, ice cubes, a layer of espresso on top of the milk".
Name materials, colours, textures and the time of day.

## Motion

Say how things move and how fast: "slowly", "in slow motion", "quick whip pan".
Physical actions with clear start and end work best. Avoid many small actions at once.
Hands, text and logos are still weak spots of many models: keep them simple or add them in editing.

## Consistency across shots

The model does not remember other shots. Repeat the character and product description word for word in every prompt.
For strong consistency, generate a reference image of the character or product first and use image-to-video.

## Text and brand

Do not ask the model to write on-screen text or exact logos. Leave clean space in the frame and add text in editing.
Mention the space: "empty area in the upper third for a title".

## Vertical video

For 9:16 say "vertical frame" and compose for it: subject in the centre, important things away from the top and bottom edges.

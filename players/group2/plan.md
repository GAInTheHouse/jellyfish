# Current strategy:

- Leave the current strategy as it is, as the baseline.

# Zone entry:

- Time when jellyfish enter both breeding and feeding zones, considering currents and time of the year (season).
- Add to memory a timing on what time it takes to travel to feeding zone

# Reproduction:

- Introduce randomness via GA or simple random changes to the children to reduce the possibility of getting to local optima. Change bits of memory using at random
- Prioritize reproducing points to spawn children in the breeding zone so they can reach the feeding zone faster; add to memory the position where offspring are more close to feeding zone

# In the zone:

- Determine optimal arrival time and duration of stay within each zone to maximize benefits
- Avoid unnecessarily long stays in the breeding zone as jellyfish can produce a limited number of children
- Predator zones can overlap with other zones so also flag or keep a possible side or part of zones as no go.

# Memory:

- Memory can be limited so instead of logging floating point numbers for directions use bits in a binary number to be able to represent information. (i.e to represent 4 directions you only need 2 bits).
- For information that doesnt need to be precise use less bits.

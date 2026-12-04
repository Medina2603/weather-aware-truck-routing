# Weather-Aware Truck Routing

React + Django web app that helps a truck driver choose the safest route based on **weather**, **load weight** and **travel time**.

- Generates 3 route options between an origin and a destination.
- Samples the weather every 10 / 25 / 50 miles at the truck's estimated arrival time at each checkpoint.
- Classifies the risk at each checkpoint (wind, rain, snow, plus load-weight rules) and recommends the best route.
- Shows routes, checkpoints, risk levels, ETAs and a weather heatmap with a 0–48 h forecast slider on a map.

> Status: in progress.

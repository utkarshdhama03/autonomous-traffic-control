# Manual test (about 15 minutes)

## Start

In PowerShell, in the project folder:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

The first start installs the Python packages and builds the web page, which needs an internet
connection and takes several minutes. After that it takes a few seconds. The browser opens
<http://127.0.0.1:8000>. Stop the program with Ctrl+C.

You need Windows, [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org/). With Docker
instead: `docker build -t atcs .`, then `docker run --rm -p 127.0.0.1:8000:8000 atcs`, and open the
same address.

## 1. Run the traffic (3 min)

1. Open **Live simulation**. **Road and traffic** is **Normal traffic** (Greater Noida road, with
   signals), **Signal control** is **Sensor-based (actuated)**, **Traffic pattern** is 0.
2. Check below the map: "Simulation. Traffic amounts are provisional, not measured delays.", and that
   Greater Noida runs with less traffic than the published count. Check
   on the map: the OpenStreetMap credit.
3. Press **Start**. The status changes to **Loading**, then **Running**. The clock runs and vehicles
   appear.
4. Set **Speed** to 20x. The clock runs faster. **On the road** and **Arrived** go up.
5. Press **Pause**. Clock and vehicles stop. Press **Resume**. They continue.

## 2. Hold a signal by hand (3 min)

1. Set **Speed** to 1x. Click the junction **Pari Chowk** on the map, or choose it under **Junction**.
2. Look at which phase is green. Press **Hold phase 2** (or another phase that is
   not green).
3. Watch the strip below: green, then **yellow** for 3 seconds, then **all red**, then your phase. It
   never jumps from green to green. If the phase has just started, it first stays green for up to
   10 seconds (the minimum green time).
4. Set **Speed** to 5x and wait. After 60 seconds of green the safety layer lets waiting traffic on another
   phase go for a short time, then your phase comes back. A hold cannot block a road forever.
5. Press **Return to automatic**. The controller takes over again.
6. The **Action log** shows both actions with their times.

## 3. Accident and emergency vehicle (3 min)

1. Press **Add an accident**. The **Events** list shows the road, "blocking a lane", and the map marks
   the place. Vehicles queue behind it. After 10 simulated minutes it says "cleared".
2. Press **Add an emergency vehicle**. The list says "driving", later "arrived". Signals on its way
   turn green for it, also after yellow and all red.

## 4. Learned controllers (2 min)

1. Under **Signal control** choose **AI: independent (IPPO)**. A note says that the settings apply to a new run.
2. Press **Start new run**. The line above the map names the same controller.
3. Try **AI: team-trained (MAPPO)** and **AI: neighbour-aware (graph attention)** in the same way.

## 5. Forecast (2 min)

1. Set **Speed** to 100x and wait until the clock shows more than 0:10:00. The **Forecast** panel first says
   "The first forecast appears after 10 simulated minutes", then lists the five roads expected to
   be fullest in 15 minutes.
2. In the list next to **Forecast** choose **Colour roads: in 15 min**. The roads on the map get
   colours. Choose **Map colours off** to remove them.
3. The forecast is for information only. No controller uses it.

## 6. Results (2 min)

1. Open **Results** at the top and choose **Final test: Greater Noida road**, then **Final test:
   large city grid (6x6)**. The table on top says where the AI is faster or slower.
2. Open **All numbers as a table** and check one number against `results\final_grid6x6.md`.

## 7. A finished run (1 min)

1. Back on **Live simulation** choose the scenario group **Single junction**, press **Start new
   run** and set the speed to 100x.
2. After the run the status is **Finished** and **Final result** shows the average trip time
   and "Traffic cleared: Yes".

## Automatic checks

```powershell
uv run pytest -q
uv run ruff check .
uv run mypy
```

All must pass. The tests take several minutes.

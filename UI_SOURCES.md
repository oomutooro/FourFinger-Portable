# Four Finger dashboard

Open **Dashboard.cmd** or reload the existing dashboard tab. The UI reads the same local snapshots. It does not require a web server, build tools, internet fonts, a new account or a worker restart.

## Using the controls

- **Markets** opens on gold. The four summaries show equity, net P&L, fresh quotes and current checks. The small graphics use up to 40 equity observations, the last 16 closed trade outcomes, the fresh quote percentage and the last 16 scans' new checks. Mini charts have independent scales. A missing history leaves its graphic blank.
- **Paper activity** filters the recorded decisions. **Follow activity** moves to the latest matching event. Selecting an instrument manually turns following off. The button beside **Analyze** expands or restores the chart.
- **Blocked signals** toggles the crosses on Markets, Analysis and Crypto bots when blocked events are present. It changes only that chart. Buy and sell markers take priority when a candle also contains a block. The activity log keeps the complete decision records.
- On narrower screens, scroll the navigation bar horizontally. The active view stays in sight when switching views. Tables scroll independently. Motion respects the system setting for reduced motion.

## Component and asset credits

The page stays in plain HTML, CSS and JavaScript. Only local assets are loaded. The design combines the following sources.

| Reference | Local implementation |
| --- | --- |
| [Uilora Interactive Tabs](https://www.uilora.com/get-started/web/components/content-blocks/feature-sections/tabs-feature?view=code) | Original implementation of the sliding active indicator, view transitions and scrollable navigation using CSS and measured tab widths. No React or Motion dependency. |
| [ForgeUI stats](https://www.forgeui.com/blocks/categories/stats) and [tabs](https://www.forgeui.com/components/tabs) | Local summary cards with live data graphics, icon navigation and segmented filters based on the layout patterns. No shadcn or Tailwind runtime. |
| [Uiverse, Bodyhc's loud-badger-7](https://github.com/uiverse-io/galaxy/blob/adbd2adde0a299a3956ea288fb444ec01891ca41/Toggle-switches/Bodyhc_loud-badger-7.html) | Adapted the sliding switch for the existing keyboard-accessible Follow activity buttons. The smaller control uses the dashboard palette and reads the actual switch state. [MIT license](trial/assets/Uiverse-LICENSE.txt). |
| [Inter by the Inter Project Authors](https://github.com/rsms/inter/blob/master/docs/font-files/InterVariable.woff2) | Local variable WOFF2 with tabular digits, bundled with its [SIL Open Font License](trial/assets/Inter-LICENSE.txt). |

The primary styles are in `trial/workspace.css`, after the existing dashboard styles. `trial/Dashboard.html` defines the page structure. The views use `trial/dashboard.js`, `trial/market_dashboard.js` and `trial/analysis.js`. To run the offline dashboard checks, use `node --test tests/*.test.js` from the project folder.

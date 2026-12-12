# UG Fitness product identity

**Underground Performance** is the design concept for UG Control, UG Live and UG Monitor. The visual identity combines near-black surfaces, athletic typography and clear status labels. The product names use text treatments. Lime is a proposed accent for owner review.

## Direction comparison

The three concept previews share the same synthetic occupancy estimate, crowd bands, environmental observations, RFID events and device states. Chromium rendered them at desktop and phone widths. Open `concepts/index.html` in the review evidence to compare the standalone layouts and screenshots.

| Criterion | A. Industrial Performance | B. Precision Analytics | C. Underground Minimal |
| --- | --- | --- | --- |
| Gym identity | Condensed heavy titles, straight panel edges and one bright focal point suggest gym signage. | Blue-gray surfaces and a compact telemetry table read as a technical control room. | High-contrast monochrome and oversized numerals feel like premium gym signage. |
| Distinctiveness | An access-desk navigation group, occupancy band strip and entrance event ledger make the composition specific to gym operations. | Aligned readouts and generous chart width convey instrumentation, with a familiar operations-console layout. | Strong rules and few surface changes create an editorial composition. |
| Operational usability | Occupancy, door activity and connection are visible together. A grouped rail gives frequent tasks persistent positions. | Recent events are visible, with occupancy smaller and adjacent to metrics of equal weight. | The current state is easy to scan. Device and alert distinctions need more text and space as the workload grows. |
| Accessibility | Text names accompany status colors, and larger type and clearly bounded controls support scanning and focus. | Labels, values and timestamps are explicit. Denser navigation and comparison tables need closer reflow checks. | White text and large numbers give strong contrast. Similar visual treatment increases reliance on reading each state label. |
| Data readability | Known occupancy ranges and current estimates sit beside the entrance feed. Temperature and relative humidity retain independent units and axes. | Separate full-width plots and aligned labels offer the strongest history comparison. | Large current values read well at distance. Shared monochrome emphasizes labels over preattentive series recognition. |
| Implementation complexity | Medium. Group the existing screens, reuse public and staff data contracts and adapt the status hierarchy by surface. | Higher. A telemetry-first layout adds information density and more table and chart work on narrow screens. | Lower for a floor display. A staff implementation needs to recover operational density and navigation context. |
| Cross-platform consistency | The occupancy-first hierarchy, type scale and state roles carry across staff, floor and Android. | Density works on desktop. A phone or television needs a different primary composition. | Typography transfers well across screens. Staff needs more visual distinctions than the floor display. |

**Selected direction A.** Staff can see the estimate, advisory and entrance activity in one pass, and reach follow-up workflows from persistent navigation. The implementation carries forward B’s separate, time-aligned environmental series and C’s large floor-display numerals. The product surfaces share a palette and a typographic hierarchy while adapting their density to the viewer’s distance and task.

## Design tokens

| Role | Color | Application |
| --- | --- | --- |
| Canvas | `#09090B` | Page and scaffold background |
| Surface and raised surface | `#141416`, `#1D1D21` | Panels, grouped content and raised controls |
| Divider and required boundary | `#34343A`, `#6A6A76` | Section separation and visible field or control edges |
| Primary and secondary text | `#F5F5F5`, `#A1A1AA` | Reading values and labels, then metadata and timestamps |
| Accent and accent ink | `#C8F542`, `#101204` | Selected controls, primary actions and web focus. Flutter uses canvas ink on the primary accent. |
| Success, warning and error | `#4ADE80`, `#FBBF24`, `#F87171` | Labeled health and feedback states |
| Temperature and relative humidity | `#FB923C`, `#60A5FA` | Distinct chart series and measurement accents |

Web uses system sans for body text and available narrow system families for display headings, with tabular numerals for comparison. Flutter uses Material 3 system typography, strong weights and tabular readings. Use a 4 px web spacing base, 8 dp and 16 dp app spacing, 6 px or dp control corners and 48 dp Android touch targets. Surface changes and rules establish depth. The web focus token uses a 2 px lime outline with a 3 px offset. Chart grid lines use the strong boundary and axis labels use secondary text. [Web tokens](../static/ug-tokens.css) · [Flutter tokens](../flutter_monitor/lib/monitor_theme.dart)

UG Control switches from the desktop rail to responsive navigation at 850 CSS px. UG Live stacks its measurement regions below 48 rem. UG Monitor pairs measurements when the panel has at least 320 dp of content width at standard text size, and bounds the content to 640 dp. The three surfaces also wrap individual status and field groups as space allows.

Calculated contrast on the raised surface is 15.41:1 for primary text, 6.56:1 for secondary text, 13.28:1 for lime and 3.15:1 for the strong boundary. The web accent ink on lime is 14.95:1 and the app canvas ink on lime is 15.72:1. The temperature and relative humidity colors on the raised surface are 7.42:1 and 6.61:1. These are token-pair calculations. Rendered component checks and assistive-technology review are separate evidence.

## Interaction and chart rationale

- Apply visibility of system status through connection text, freshness timestamps, advisory labels and clear feedback. Use front-desk language such as check-in, walk-in and device status.
- Apply recognition through grouped navigation, consistent control placement and units beside readings. Preserve keyboard focus and context through polling. Label fields and show errors where staff can act on them.
- Use Gestalt proximity to group occupancy with its advisory, and align comparable values and timestamps. Use consistent boundaries for interactive elements and keep current measurements visually separate from history.
- Show measurements on a time axis with units, independent ranges, and gaps where samples are missing. Make the available observations readable in text or a table. The segmented crowd scale identifies staff-configured advisory ranges for the estimated count of open visits. Treat the top range as open-ended.
- Apply WCAG 2.2 AA and Material 3 as engineering targets. Assess usability, reliability, compatibility and accessibility in the adviser-directed ISO/IEC 25010:2011 evaluation with the corresponding evidence. [Owner review](patch04-owner-review.md) · [Technical evaluation](technical-evaluation.md)

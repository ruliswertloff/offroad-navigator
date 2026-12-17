# נווט שטח

דף אחד (`index.html`) שמתכנן מסלולי שטח, מציג אותם במעוף ציפור ומייצא GPX.

נתוני מפה: © OpenStreetMap contributors, Israel Hiking Map, OpenTopoMap (CC-BY-SA).
אב-טיפוס: גדר ההפרדה ושטחי A ו-B נחסמים לפי OpenStreetMap בלבד. יש לבדוק כל מסלול מול מפה רשמית.

תיקיית data נבנית אוטומטית פעם בחודש (Actions, map-data) מנתוני OpenStreetMap (ODbL) דרך Geofabrik.

עסקים: Overture Maps Foundation, overturemaps.org (Meta, Microsoft, Foursquare ואחרים; CDLA-Permissive-2.0, Apache-2.0, CC0-1.0).

## Marked trails
`tools/routes.py` turns OpenStreetMap route relations (hiking, MTB, bicycle, 4x4) into `data/routes.json` (list) and `data/m/*.json` (lines). Ways on such trails carry `mk` and `rel`, and the planner prefers them. Road grades come from `tracktype`, `smoothness` and `4wd_only`.

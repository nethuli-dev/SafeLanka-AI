# Homepage photographs: sources and licences

The homepage photographs are stored in `frontend/src/assets/photos/`; no image is loaded from another website. The same credits are shown to visitors under **Photo credits** at the end of the homepage (data: `frontend/src/lib/photos.ts`).

All files came from Wikimedia Commons on 26 December 2026. Author, licence and restrictions were read from each file's Commons record through its public API. Unsplash and Pexels were not used, because their pages refused automated access and the licence of a specific photo could not be checked.

| Used for | Files | Title and source | Author | Licence | Place |
| --- | --- | --- | --- | --- | --- |
| Hero | `hero-*` | [Ella Gap (Valley), dramatic clouds over mountains of Sri Lanka](https://commons.wikimedia.org/wiki/File:Ella_Gap_(Valley),_dramatic_clouds_over_mountains_of_Sri_Lanka.jpg) | Vyacheslav Argenberg | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Ella, Sri Lanka |
| Flood preparedness | `flood-*` | [Sri Lanka - 043 - Weathering the monsoon](https://commons.wikimedia.org/wiki/File:Sri_Lanka_-_043_-_Weathering_the_monsoon_(1632251492).jpg) | McKay Savage | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/) | Sri Lanka (2007) |
| Landslide safety | `landslide-*` | [Ella Valley, Sri Lanka, Slopes](https://commons.wikimedia.org/wiki/File:Ella_Valley,_Sri_Lanka,_Slopes.jpg) | Vyacheslav Argenberg | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Ella, Sri Lanka |
| Lightning and thunderstorms | `lightning-*` | [Lightning bolt, Johnston, Iowa](https://commons.wikimedia.org/wiki/File:Lightning_bolt,_Johnston,_Iowa_(27661834650).jpg) | Kevin Skow, NOAA National Weather Service | Public domain | Iowa, United States |
| Tsunami preparedness | `tsunami-*` | [Mirissa Sri Lanka](https://commons.wikimedia.org/wiki/File:Mirissa_Sri_Lanka_(29446442583).jpg) | dronepicr | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/) | Mirissa, Sri Lanka |
| Household emergency kit | `kit-*` | [First Aid Kit for Immediate Emergency Response 01](https://commons.wikimedia.org/wiki/File:First_Aid_Kit_for_Immediate_Emergency_Response_01.jpg) | ABORISADEADETONA | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) | Not recorded |
| Family emergency plan | `plan-*` | [Person writing in a notebook while sitting at a desk](https://commons.wikimedia.org/wiki/File:Person_writing_in_a_notebook_while_sitting_at_a_desk.jpg) | Shixart1985 | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/) | Not recorded |

The homepage screenshots in `docs/assets/screenshots/` show these photographs too. The root README credits them next to the images.

## Changes made

Every photograph was cropped, resized and saved as AVIF and WebP. In the dark theme they are shown slightly darker. Camera metadata was not kept.

## Rules when changing a photograph

- CC BY requires the author, a link to the licence and a note of the changes wherever the photo is shown, so keep **Photo credits** on the page.
- Update `photos.ts`, this table and the alt text in all three languages together.
- The photographs are illustrations. None may be presented as a current event or as an official Sri Lankan warning.

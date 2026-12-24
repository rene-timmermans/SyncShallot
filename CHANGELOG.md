# Wijzigingen

Nieuwe functies en verbeteringen per versie. Installatiepakketten staan bij de
[releases](https://github.com/rene-timmermans/SyncShallot/releases).

## [1.3.5](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.5) (23 december 2026)

- Dubbele bestanden zoeken slaat paden over die naar hetzelfde bestand wijzen, bijvoorbeeld via een bind mount of een dubbel gekoppelde netwerkshare. Opruimen kon dan het enige exemplaar verwijderen.
- Een map of bestand zonder toegang, zoals lost+found, stopt het vergelijken niet meer. Het wordt gemeld en overgeslagen, samen met alles wat eronder staat.
- Restanten van onderbroken kopieën worden herkend en nooit gekopieerd. Op het doel zijn ze te isoleren of te verwijderen.
- Lege bestanden gelden niet meer als dubbele bestanden. Boven de resultaten staat per reden hoeveel er is overgeslagen.
- Windows: alleen-lezen bestanden en mappen op het doel zijn te vervangen, isoleren en verwijderen, en acties op diepere mappen nemen de inhoud mee. De installer ruimt programmabestanden van een oudere versie op.
- Linux: het programma laadt geen Python-modules meer uit de map waarin het wordt gestart.
- Bestandsnamen worden in tooltips altijd letterlijk getoond, en een profiel met een andere herstelmap vraagt eerst om bevestiging.
- Een volle herstelschijf verbergt de oorspronkelijke foutmelding niet meer. De handleiding beschrijft de herstelmap en de grenzen uitgebreider.

## [1.3.4](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.4) (12 december 2026)

- Zelfstandige Windows x64-installer voor dezelfde synchronisatie, duplicatencontrole en offline hulp.

## [1.3.3](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.3) (10 december 2026)

- Cosmetisch: Dubbele bestanden zoeken heeft dezelfde kaderopbouw als het hoofdvenster, met Te controleren map en Herstel- en isolatiemap naast elkaar, een kader Resultaten en onderaan de keuzes naast Voortgang met Stoppen.
- In dat venster blijven de voortgangsbalken op hun plek, toont de bestandsbalk de snelheid, is de samenvatting groot en vet en loopt de laatste kolom door tot de rand. Uitsluiten toont uitleg als het uitstaat.
- De horizontale schuifbalk onder de resultaatpanelen verschijnt alleen nog als de kolommen niet passen, en dan op beide panelen tegelijk.

## [1.3.2](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.2) (10 december 2026)

- Cosmetisch: mappen, Richting, Vergelijking, Resultaten, Op geselecteerde rijen en Voortgang staan elk in een kader met de titel in de rand, in twee kolommen die samenvallen met de resultaatpanelen.
- Kaders en tabellen delen één buitenlijn, de knoppen en velden erin één binnenlijn; ook de mascotte en de knop Dubbele bestanden zoeken… staan daarop.
- Voortgang en Stoppen staan naast Op geselecteerde rijen; de balken blijven op hun plek, ook zonder taak, zodat de tabel niet meer verspringt.
- De laatste tabelkolom vult het paneel tot de rand.

## [1.3.1](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.1) (10 december 2026)

- Cosmetisch: de mapvelden en de keuzelijsten Richting en Vergelijking staan in hetzelfde raster, met de rechterhelft gelijk aan het rechterpaneel.
- Kiezen…, de labels Richting en Vergelijking, Actie instellen en Stoppen vormen één even brede kolom; de mapvelden beginnen op dezelfde lijn als Vergelijken en de tabellen.
- Nieuwe schermafdruk in de README.

## [1.3.0](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.0) (10 december 2026)

- Tijdens het uitvoeren toont de voortgang de actuele snelheid en de geschatte resterende tijd. Het totaalpercentage is gebaseerd op de bytes die nog gekopieerd en gecontroleerd moeten worden, in plaats van op het aantal acties.
- De voortgangsbalken heten nu Huidig bestand en Totaal, en het huidige bestand staat bovenaan.
- Een stop op verzoek wordt in de gekozen taal gemeld in plaats van als "cancelled".

## [1.2.0](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.2.0) (10 december 2026)

- Herstelkopieën en isoleren zijn uit te schakelen onder Opties → Instellingen…. Overschreven bestanden worden dan direct vervangen, zonder herstelmap of logboek; nieuwe kopieën worden nog steeds gecontroleerd.
- Een leeggemaakt herstelpad wordt na een vergelijking niet meer automatisch opnieuw ingevuld.
- Te weinig ruimte voor herstelkopieën wordt vóór de eerste actie gemeld, met de benodigde ruimte en een knop om de herstelmap te wijzigen. Een mislukte poging laat geen lege map achter.
- Knoppen met focus krijgen een doorlopende rand in plaats van een stippellijn, en het hoofdvenster start op Vergelijken.

## [1.1.1](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.1.1) (23 november 2026)

- De samenvatting boven de resultatenlijst is twee punten groter en vetgedrukt, zodat aantallen en geplande acties beter opvallen.

## [1.1.0](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.1.0) (22 november 2026)

- Aparte functie voor het vinden en opruimen van identieke bestanden binnen één map met submappen, met een beschermd bewaard exemplaar per groep.
- Herstelmapproblemen krijgen een gerichte melding met het ingestelde pad en een knop om die locatie te wijzigen; de locatie wordt vooraf gecontroleerd.

## [1.0.0](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.0.0) (22 november 2026)

- Eerste stabiele release met beschermde bron, drie synchronisatierichtingen en installatiepakketten voor Debian/Ubuntu, Fedora en Arch.
- Instellingen en taalkeuze staan onder Opties; herkenbare knoppen en verstelbare kolommen geven de resultaten meer ruimte.
- Voortgang toont afgeronde acties en de bytes en het percentage van het huidige bestand, inclusief isolatie en controle van kopieën.
- Over-venster en doorzoekbare offline handleiding in vijf talen sluiten aan op PixelPickle en SoundSausage, met inhoudsopgave, onderwerpnavigatie en F1.
- Isoleren behoudt de mappenstructuur van bestanden zonder lege takken in de herstelmap op te nemen.

## [0.1.1](https://github.com/rene-timmermans/SyncShallot/releases/tag/v0.1.1) (21 november 2026)

- Installatiepakketten voor Debian/Ubuntu, Fedora en Arch, inclusief startcommando, icoon en menu-item.
- Downloadlink en installatie-instructies bovenaan de README.
- Automatische builds, tests en installatiecontroles vóór publicatie.

## [0.1.0](https://github.com/rene-timmermans/SyncShallot/releases/tag/v0.1.0) (21 november 2026)

- Eerste ontwikkelversie met twee gekoppelde panelen, snelle en grondige vergelijking en drie synchronisatierichtingen.
- Beschermde bron, controleerbare actieplannen, herstelkopieën bij overschrijven en extra doelbestanden selectief isoleren of verwijderen.
- Nederlands, Engels, Duits, Frans en Spaans; een nieuwe sjalotmascotte naast PixelPickle en SoundSausage.

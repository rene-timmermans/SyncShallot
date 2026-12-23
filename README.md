# SyncShallot

**Nederlands** · [English](README.en.md)

<img src="syncshallot/assets/syncshallot.png" width="64" alt="SyncShallot-icoon">

De gemakkelijkste manier om je backup schijven te synchroniseren, zonder onnodige bestanden op je backups te laten staan!

Vervang je een bestand op je hoofdschijf, dan blijft de oude versie vaak op je back-up staan.
SyncShallot laat zien wat er ontbreekt, wat is veranderd en wat alleen nog op de back-up staat.
Je kiest zelf wat je bijwerkt, apart zet of verwijdert. De bron blijft standaard beschermd.

![Twee mappen vergelijken met SyncShallot](docs/screenshots/syncshallot.png)

De huidige versie is **1.3.5**.

## Wat het kan

**Vergelijken**

- Twee mappen vergelijken, inclusief alle submappen en verborgen bestanden.
- Werken met mappen op je computer, USB-schijven en gekoppelde netwerkshares.
- Snel vergelijken op grootte en datum, of grondig de bestandsinhoud controleren voor meer zekerheid.
- Bestanden naast elkaar bekijken en zoeken of filteren op verschillen, extra doelbestanden en conflicten.

**Synchroniseren**

- Nieuwe en gewijzigde bestanden van de bron naar je back-up kopiëren.
- Zelf bepalen welke map leidend is, ook als een bestand op de back-up een nieuwere datum heeft.
- De bron beschermd houden, of wijzigingen eraan bewust toestaan voor omgekeerde of tweerichtingssynchronisatie.
- Eerst alle voorgestelde acties controleren en bevestigen; na afloop opnieuw vergelijken.

**Opruimen en herstel**

- Zien welke bestanden alleen nog op je back-up staan, bijvoorbeeld een oude video die in de bron is vervangen door een betere versie.
- Extra bestanden laten staan, isoleren in een aparte map of definitief verwijderen.
- Bij isoleren de oorspronkelijke mappenstructuur behouden, zonder lege mappen mee te nemen.
- Overschreven bestanden eerst bewaren in een herstelmap. Geïsoleerde en bewaarde bestanden kun je handmatig terugzetten.
- Een aparte bevestiging voor definitief verwijderen, zonder prullenbak of herstelkopie.

**Dubbele bestanden zoeken**

- Eén map met submappen controleren op identieke bestanden, ook als ze anders heten.
- De inhoud controleren met bestandshashes en een volledige inhoudsvergelijking; dit zoekt exacte kopieën, geen alleen visueel gelijkende foto’s.
- Per groep kiezen welk exemplaar blijft staan en de overige laten staan, isoleren of na bevestiging verwijderen.
- Eerst alle acties controleren. Het aangewezen bewaarde exemplaar kan niet voor opruimen worden geselecteerd.
- Geïsoleerde kopieën bewaren met hun mappenstructuur, zodat je ze handmatig kunt terugzetten.

**Werkruimte**

- Twee gekoppelde panelen met verstelbare kolommen die hun breedte onthouden.
- Voortgang voor de hele taak en het huidige bestand, met de mogelijkheid om te stoppen.
- Mappen en voorkeuren als profiel bewaren voor een volgende keer, en bestanden of mappen uitsluiten.
- Een interface die de lichte of donkere kleuren van je Linux-bureaublad volgt.

**Hulp**

- Een doorzoekbare handleiding in vijf talen via **Help → Handleiding** en **F1**, ook zonder internet.
- Een klikbare inhoudsopgave, zoeken met gemarkeerde treffers en **Vorige/Volgende** om door de onderwerpen te bladeren.
- Praktische uitleg over vergelijken, synchroniseren, isoleren, verwijderen en herstellen. De handleiding kan naast je werk open blijven staan.

## Installeren

**Windows 10 en 11 (x64)** — Open de [Windows-installer (.exe)](https://github.com/rene-timmermans/SyncShallot/releases/download/v1.3.5/syncshallot-1.3.5-windows-x64-setup.exe) en start SyncShallot via het startmenu. Python en Qt zijn inbegrepen.

**Linux** — Download het pakket voor jouw distributie bij de nieuwste
[release](https://github.com/rene-timmermans/SyncShallot/releases/latest).
Je pakketbeheerder installeert de benodigde onderdelen automatisch mee.
Daarna staat SyncShallot in het toepassingenmenu, of start je het met `syncshallot`.

Voer het installatiecommando uit in de map waarin je het pakket hebt gedownload.

| Distributie | Download 1.3.5 | Installeren | Verwijderen |
|---|---|---|---|
| Arch Linux | [Arch-pakket](https://github.com/rene-timmermans/SyncShallot/releases/download/v1.3.5/syncshallot-1.3.5-1-any.pkg.tar.zst) | `sudo pacman -U ./syncshallot-1.3.5-1-any.pkg.tar.zst` | `sudo pacman -R syncshallot` |
| Debian 13 / Ubuntu 26.04 of nieuwer | [Debian/Ubuntu (.deb)](https://github.com/rene-timmermans/SyncShallot/releases/download/v1.3.5/syncshallot_1.3.5-1_all.deb) | `sudo apt install ./syncshallot_1.3.5-1_all.deb` | `sudo apt remove syncshallot` |
| Fedora | [Fedora (.rpm)](https://github.com/rene-timmermans/SyncShallot/releases/download/v1.3.5/syncshallot-1.3.5-1.noarch.rpm) | `sudo dnf install ./syncshallot-1.3.5-1.noarch.rpm` | `sudo dnf remove syncshallot` |

Op Ubuntu moet de universe-pakketbron ingeschakeld zijn. De Debian/Ubuntu-pakketten zijn niet geschikt voor Ubuntu 24.04 en Debian 12.

## Taal

SyncShallot is er in het Nederlands, Engels, Duits, Frans en Spaans.
Kies een andere taal via **Opties → Taal**. De keuze blijft bij de volgende start bewaard;
de handleiding is beschikbaar in dezelfde taal.

## Wat er nieuw is

**[1.3.5](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.5)** Bestanden die via twee paden zichtbaar zijn gelden niet meer als dubbel, en één ontoegankelijke map houdt het vergelijken niet meer tegen. Op Windows werken alleen-lezen bestanden en acties op diepere mappen nu goed.

**[1.3.4](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.4)** Windows x64-installer met de toepassing en de offline handleiding.

**[1.3.3](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.3)** Cosmetische verbeteringen: Dubbele bestanden zoeken heeft dezelfde kaderopbouw als het hoofdvenster, en de onderste schuifbalk verschijnt alleen nog als de kolommen niet passen.

**[1.3.2](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.2)** Cosmetische verbeteringen: alle onderdelen staan in kaders met de titel in de rand, op twee vaste lijnen, en de voortgang staat naast de rij-acties zodat de tabel meer ruimte krijgt.

**[1.3.1](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.1)** Cosmetische verbeteringen: mappen, keuzelijsten, knoppen en tabellen staan netjes in dezelfde kolommen.

**[1.3.0](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.0)** Tijdens het uitvoeren zie je de snelheid en de geschatte resterende tijd. De voortgangsbalken hebben een duidelijk label: het huidige bestand boven, het totaal eronder.

**[1.2.0](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.2.0)** Herstelkopieën en isoleren kun je uitschakelen als je ze niet nodig hebt, een leeggemaakt herstelpad blijft leeg en bij te weinig ruimte zie je hoeveel er nodig is. Knoppen hebben geen stippellijn meer.

**[1.1.1](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.1.1)** De samenvatting boven de resultatenlijst is groter en vetgedrukt, zodat de uitkomst beter opvalt.

**[1.1.0](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.1.0)** Vind identieke bestanden binnen één map en submappen, kies welk exemplaar je bewaart en isoleer of verwijder de overige kopieën. Ook krijg je duidelijkere hulp bij een onbereikbare herstelmap.

**[1.0.0](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.0.0)** Eerste stabiele release, met een overzichtelijke werkruimte, zichtbare voortgang, isoleren zonder lege mappen en een volledige offline handleiding.

Alle wijzigingen staan in het [changelog](CHANGELOG.md).

## Licentie

SyncShallot is vrije software onder de [GNU General Public License v3.0 of later](LICENSE).

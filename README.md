# TvBoxEight

Trasforma un vecchio mini PC con Debian in un lettore per la TV: YouTube si usa dal divano con un telecomando, e i video si mandano dal telefono con un tocco.

**[Scarica l'app Android](https://github.com/baleight/TvBoxEight/releases/latest/download/TvBoxEight.apk)** · [Tutte le versioni](https://github.com/baleight/TvBoxEight/releases)

> L'app da sola non riproduce niente: serve il mini PC con TvBoxEight, collegato alla TV e alla stessa rete Wi-Fi.

![Il menu di TvBoxEight](docs/menu.png)

*Le schermate vengono da una pagina di prova: sulla TV, al posto dei riquadri, c'è YouTube.*

## Stato del progetto

La versione 1.8.0 è la prima pubblica. Prima di usarla è giusto sapere che cosa è stato provato.

- **Provato sul mini PC, nelle versioni precedenti:** YouTube con il telecomando, riproduzione con mpv, menu, audio e test di internet.
- **Provato solo al computer:** la nuova grafica, l'invio e il telecomando dal telefono, gli aggiornamenti firmati, il firewall, l'installazione da zero e i giochi (Impostore dalla 1.12.0, Crono Mania dalla 1.13.0, Scarabocchio e Chi l'ha detto? dalla 1.14.0) e i film da chiavetta USB (dalla 1.14.0).
- **Ancora da provare su apparecchi veri:** l'app su un telefono, il risveglio dalla sospensione, l'aggiornamento dell'app da una versione all'altra, i codici QR dei giochi inquadrati da un telefono, una chiavetta USB vera nel pannello **USB e file**.

Se qualcosa non va, apri una [segnalazione](https://github.com/baleight/TvBoxEight/issues) con il modello del mini PC o del telefono e ciò che è successo.

## Cosa fa

**Sulla TV**
- Si accende direttamente su YouTube a schermo intero, senza desktop.
- Si comanda con frecce e OK, o puntando con l'air mouse. Il tasto menu del telecomando apre al centro dello schermo un [menu](#il-menu) con app, giochi e strumenti.
- I video partono in mpv, che usa la decodifica hardware: scorrono bene anche su un processore lento.
- Apre film, musica e foto da una [chiavetta USB](#film-da-chiavetta-usb) o dalla memoria del mini PC.
- Salta le parti sponsorizzate segnalate da [SponsorBlock](https://sponsor.ajay.app) e nasconde Shorts e Reel.
- Ha la ricerca con tastiera a schermo, la riparazione dell'audio, il test di internet, un terminale e i comandi per riposo, riavvio e spegnimento.

**Dal telefono**
- Trova da sola la TV sul Wi-Fi, senza indirizzi né codici.
- Riceve un video da "Condividi" o "Apri con" e lo apre sulla TV. Il video lo scarica il mini PC.
- Ha un player collegato alla TV: mostra l'anteprima del video, senza audio. Sposti il cursore, vedi il punto sul telefono e quando lo lasci la TV va lì.
- Fa da telecomando per il mini PC: frecce e OK per passare da un video all'altro, touchpad per muovere il cursore (un tocco fa clic, due dita scorrono), Indietro, Home, menu e volume. Richiede la versione 1.10.0 anche sul mini PC.
- Mette in pausa il video, va avanti e indietro e lo chiude.

**Con gli amici**
- Giochi di società sulla TV, ognuno con il suo telefono: si entra inquadrando un codice QR. Ci sono [Impostore, Crono Mania, Scarabocchio e Chi l'ha detto?](#giochi).

**Da solo**
- App e mini PC si aggiornano dalle versioni pubblicate qui.
- Il mini PC può andare a riposo quando non lo usi.

| Ricerca | Collegamento del telefono |
|---|---|
| ![Tastiera di ricerca](docs/ricerca.png) | ![Collegamento del telefono](docs/telefono.png) |

## Cosa serve

- **Mini PC** a 64 bit con uscita HDMI. Il progetto nasce su un NEXCOM NDIS B326F (Intel Celeron J3160, 8 GB di RAM). Su altri processori Intel recenti può servire un driver video diverso da `i965-va-driver`.
- **Debian 13** senza ambiente desktop.
- **Cavo di rete** tra mini PC e modem: consigliato, e necessario per il risveglio dal telefono.
- **Telecomando air mouse USB.** La configurazione è per il modello G10 (dongle `1915:1025`). Con un altro va cambiato l'identificativo in `keyd-telecomando.conf`. Funzionano anche mouse e tastiera.
- **Telefono Android 7** o successivo, per l'app.

## Installare l'app sul telefono

1. Dal telefono, scarica **[TvBoxEight.apk](https://github.com/baleight/TvBoxEight/releases/latest/download/TvBoxEight.apk)** e aprilo.
2. Se Android lo chiede, consenti l'installazione dal browser che stai usando. L'app non è sul Play Store, quindi l'avviso è normale.
3. Sulla TV apri il menu e premi **Invia dal telefono**.
4. Apri l'app: trova la TV e si collega. Si fa una volta sola per telefono.

In alternativa, dalla versione 1.11.0, inquadra con la fotocamera il codice QR che compare sulla TV: si apre una pagina da cui scaricare l'app oppure aprirla e collegarla a quel mini PC.

Da quel momento, in un'altra app scegli **Condividi** o **Apri con**, poi **TvBoxEight**. Il video parte sulla TV e sul telefono si apre il player.

Per l'anteprima il telefono scarica lo stesso video, quindi usa Wi-Fi e batteria finché il player è aperto. Se un sito non permette di aprirlo due volte, l'anteprima manca ma il cursore funziona. Il cursore richiede la versione 1.9.0 anche sul mini PC.

**Quali video funzionano:** i link diretti, come `.m3u8` e `.mp4`. Non funzionano i video protetti (Netflix, Prime Video, Disney+), le normali pagine web e i file salvati sul telefono. Alcuni link scadono dopo poco o valgono solo per il telefono che li ha aperti.

**Senza app**, o con un iPhone, apri nel browser l'indirizzo che compare sulla TV e incolla il link.

## Giochi

Dalla versione 1.12.0, sul mini PC e nell'app. Si gioca al massimo in 12; i giochi si fanno nella stessa sala, quindi per cambiare gioco nessuno deve rientrare.

1. Sulla TV apri il menu e scegli un gioco nella sezione **Giochi**.
2. Ogni giocatore inquadra con la fotocamera il codice QR della partita, scrive il suo nome ed entra. Con Android si può giocare dall'app, con un iPhone o senza app dal browser. Chi ha già l'app collegata alla TV preme **Giochi** nell'app.
3. Scegli la modalità (qui si può anche cambiare gioco) e premi **Inizia**, con il telecomando della TV o dal telefono di chi è entrato per primo (ha una stella accanto al nome).

![Una domanda di Crono Mania sulla TV](docs/giochi-tv.png)

Ogni gioco ha un colore, uguale sulla TV e sui telefoni, e ogni giocatore un pallino con la sua iniziale. Sul telefono, prima di cominciare, ci sono le regole in tre passi.

### Impostore

Servono almeno 3 giocatori. Tutti ricevono sul telefono la stessa parola, per esempio *Cena*. Uno solo, l'impostore, no. Per vedere la propria carta si tiene premuto: così chi è seduto accanto non la legge.

| Modalità | Cosa riceve l'impostore |
|---|---|
| Facile | Un aiuto, per esempio *Natale*. Sa di essere l'impostore |
| Confusing | Una parola simile, per esempio *Pranzo*. Non sa di essere l'impostore |
| Difficile | Niente. Sa di essere l'impostore |

La TV indica chi parla per primo. A turno ognuno dice una parola che c'entra con la sua, senza svelarla. Poi si discute e si vota a voce chi è l'impostore. **Svela l'impostore** mostra chi era e qual era la parola; **Altro round** ne fa partire un altro con una parola nuova.

Il tasto Indietro nasconde il pannello senza chiudere la partita: per riprenderla riapri **Giochi**. La partita si chiude con **Termina la partita**, o da sola dopo 10 minuti con il pannello chiuso.

Le parole sono in `tvbox-deploy/salotto-yt/parole.json`: ogni riga ha parola, aiuto e parola simile, e si possono aggiungere o cambiare.

### Crono Mania

Dalla versione 1.13.0. Servono almeno 2 giocatori. La TV mostra un evento, per esempio *Scoperta dell'America*, e ognuno indovina l'anno dal telefono prima che scada il tempo: 10, 20 o 30 secondi, a scelta.

| Modalità | Sul telefono | Punti |
|---|---|---|
| Facile | Quattro anni tra cui scegliere | 1 a chi indovina |
| Difficile | Un campo in cui scrivere l'anno | 3 all'anno esatto, 2 a chi va più vicino di tutti, 1 a chi sbaglia di 10 anni al massimo |

La risposta inviata non si cambia. Quando il tempo scade, o appena tutti hanno risposto, la TV mostra l'anno giusto e la classifica; dopo qualche secondo parte la domanda successiva. Una partita dura 10 domande, poi vince chi ha più punti. In difficile i punti non si sommano, vale il migliore; "il più vicino" conta solo se rispondono almeno in due.

Gli eventi sono in `tvbox-deploy/salotto-yt/eventi.json`, ognuno con il suo anno (solo dopo Cristo): si possono aggiungere o correggere.

### Scarabocchio

Dalla versione 1.14.0. Da 3 a 6 giocatori, una decina di minuti a partita. È il telefono senza fili, disegnato.

1. Ognuno scrive sul telefono una frase buffa, o ne tocca una delle tre proposte.
2. La frase passa al giocatore dopo, che la disegna col dito.
3. Il disegno passa al successivo, che vede solo quello e scrive che cosa crede che sia.
4. Si continua così, un disegno e una frase, finché ogni foglio è passato da tutti.
5. La TV scopre un foglio per volta, un passaggio a ogni **Avanti**. Poi ognuno vota dal telefono il passaggio più divertente, tranne il suo: ogni voto è un punto per chi l'ha fatto.

Ci sono 60 secondi per scrivere, 75 per disegnare, 45 per indovinare e 40 per votare. Allo scadere il telefono consegna da solo quello che c'è. Chi non ha scritto niente passa una delle sue frasi proposte o quella di prima; chi non ha disegnato passa un foglio bianco. **Salta l'attesa** e **Chiudi il voto** mandano avanti senza aspettare tutti, e chiedono conferma.

| Modalità | Cosa cambia |
|---|---|
| Classico | Si disegna senza sorprese |
| Imprevisti | A ogni giro di disegni una regola in più: un solo tratto senza staccare il dito, tempo dimezzato, inchiostro che svanisce mentre disegni, o l'altra mano |

Chi entra a partita iniziata gioca dalla successiva. Chi esce a metà non viene aspettato, e i voti presi da lì in poi si perdono.

Le frasi proposte sono in `tvbox-deploy/salotto-yt/frasi.json`: si possono aggiungere o cambiare, ne servono almeno 18 e non più lunghe di 60 caratteri.

### Chi l'ha detto?

Dalla versione 1.14.0. Servono almeno 3 giocatori, e funziona meglio tra persone che si conoscono.

1. La TV mostra una domanda, per esempio *Cosa porteresti su un'isola deserta?*. Tutti rispondono dal telefono, in segreto, entro 60 secondi.
2. La TV mostra le risposte una per volta, in ordine casuale. Per ognuna tutti, tranne chi l'ha scritta, toccano sul telefono il nome di chi pensano sia l'autore, entro 20 secondi.
3. La TV svela l'autore e che cosa ha scelto ognuno, poi passa alla risposta dopo.

Chi indovina prende 1 punto. L'autore prende 1 punto per ogni giocatore che ha scelto un altro nome; chi non sceglie non conta.

| Modalità | Domande |
|---|---|
| Breve | 3 |
| Lunga | 6 |

Se si è in più di 6, a ogni domanda si scoprono 6 risposte scelte a caso, per non allungare troppo. Con una sola risposta non c'è niente da indovinare e si passa alla domanda dopo. Allo scadere il telefono invia da solo ciò che è scritto. **Chiudi le risposte**, **Svela chi l'ha detto** e **Avanti** mandano avanti senza aspettare.

Le domande sono in `tvbox-deploy/salotto-yt/domande.json`: si possono aggiungere o cambiare.

### Codice QR del Wi-Fi

Per far entrare gli amici nel Wi-Fi senza dettare la password, salvala una volta sul mini PC:

```bash
sudo -u tv python3 /home/tv/salotto-yt/giochi.py wifi "Nome della rete"
```

Il comando chiede la password. Da quel momento il pannello **Giochi** mostra due codici: il primo fa entrare nel Wi-Fi, il secondo nella partita. Per toglierlo: `sudo -u tv python3 /home/tv/salotto-yt/giochi.py wifi --togli`.

- La password resta scritta in chiaro sul mini PC, in un file che legge solo l'utente `tv`. Chiunque veda la TV con **Giochi** aperto può entrare nel Wi-Fi.
- Una rete ospiti del modem di solito non va bene: tiene i telefoni separati dal mini PC, che quindi non risponde.

## Installare il mini PC

### 1. Debian

Segui i capitoli da 1 a 5 e il 7 del [manuale](docs/manuale-debian.md). Crea un utente di nome **`tv`**: gli script usano quel nome.

### 2. TvBoxEight

Sul mini PC, con un utente che può usare `sudo`:

```bash
sudo apt install -y curl
mkdir tvboxeight && cd tvboxeight
curl -fLO https://github.com/baleight/TvBoxEight/releases/latest/download/TvBoxEight-minipc.tar.gz
tar xzf TvBoxEight-minipc.tar.gz
sudo sh tvbox-deploy/prepara.sh
```

Lo script installa i programmi, imposta l'accesso automatico dell'utente `tv` e avvia YouTube sulla TV. È pensato per un Debian appena installato e dedicato a questo uso.

### 3. Protezioni e aggiornamenti automatici

Lo script disattiva l'accesso SSH con password, quindi prima serve una chiave. Dal tuo computer:

```bash
ssh-keygen -t ed25519
ssh-copy-id tv@INDIRIZZO_DEL_MINI_PC
```

Poi, sul mini PC:

```bash
sudo sh tvbox-deploy/sicurezza.sh applica
```

Entro 5 minuti apri un **nuovo** collegamento SSH ed esegui `sudo tvbox-sicurezza conferma`. Se non ci riesci, firewall e regole SSH si annullano da soli e non resti chiuso fuori.

### 4. Riposo automatico (facoltativo)

Non tutti i mini PC si risvegliano bene, quindi va provato prima:

```bash
sudo tvbox-energia controlla   # cosa supporta il mini PC
sudo tvbox-energia prova       # si sospende e si risveglia dopo un minuto
sudo tvbox-energia attiva      # solo se la prova è riuscita
```

Una volta attivo, il mini PC si sospende dopo 30 minuti senza telecomando né audio, o dopo 5 se la TV risulta spenta. Se durante la prova non si risveglia, premi il suo tasto di accensione.

## Il menu

Si apre e si chiude con il tasto menu del telecomando, o con il pulsante Menu dell'app. Ci si muove con le frecce e OK oppure con l'air mouse; Indietro o un clic fuori dal pannello lo chiudono.

| Sezione | Pulsante | Cosa fa |
|---|---|---|
| App | YouTube | La pagina iniziale di YouTube |
| | Cerca | Ricerca con tastiera a schermo |
| | Iscrizioni, Cronologia | Le pagine del tuo account YouTube |
| | USB e file | Film, musica e foto da una [chiavetta USB](#film-da-chiavetta-usb) o dalla memoria del mini PC |
| | Invia dal telefono | Collega un telefono. In **Schermo** puoi sostituirlo con Web Video Caster |
| Giochi | Impostore, Crono Mania, Scarabocchio, Chi l'ha detto? | Apre la sala dei [giochi](#giochi) con quel gioco già scelto e mostra i codici QR per entrare. Se c'è una partita in corso, torna a quella |
| Strumenti | Altri video | Mostra o nasconde consigliati e commenti sotto il video |
| | Ricarica | Ricarica la pagina |
| | Schermo | Schermo intero, grandezza dei testi, scelta del lettore e dell'app per il telefono |
| | Sistema audio | Toglie il muto e riavvia l'audio HDMI se è sparito |
| | Test internet | Misura velocità e ritardo |
| | Sistema | Terminale, riavvio del browser, riposo, riavvio e spegnimento |

Durante un video: OK mette in pausa, sinistra e destra saltano 10 secondi, su e giù un minuto, Indietro torna a YouTube. Il tasto menu mostra titolo e avanzamento: per aprire il menu chiudi prima il video.

## Film da chiavetta USB

Dalla versione 1.14.0. Inserisci la chiavetta nel mini PC e apri **USB e file** dal menu: la chiavetta compare da sola nel giro di qualche secondo.

- Scegli la chiavetta, oppure **Memoria del mini PC** per i file nella cartella dell'utente `tv`. Si vedono solo cartelle, film, musica e foto.
- OK su un film lo fa partire in mpv, con gli stessi tasti dei video di YouTube. Indietro chiude il film e torna all'elenco.
- Di ogni film si ricorda il punto in cui eri arrivato: la volta dopo puoi scegliere **Riprendi** o **Dall'inizio**.
- Se il file ha più lingue, parte l'audio in italiano. I sottotitoli con lo stesso nome del film (`Film.mkv` e `Film.srt`) si caricano da soli.
- La chiavetta è aperta in sola lettura: a film chiuso puoi staccarla senza espellerla.

Si leggono le chiavette e i dischi USB in FAT32, exFAT, NTFS ed ext4. Per copiare film nella memoria del mini PC usa `scp` da un computer verso una cartella dell'utente `tv`, per esempio `/home/tv/Film`.

## Aggiornamenti

- **App:** quando esce una versione nuova compare "Aggiorna l'app". Il primo aggiornamento chiede conferma. Dopo, con Android 12 o successivo, di solito si installa da sola quando il telefono è fermo e in Wi-Fi.
- **Mini PC:** ogni notte alle 4:30, dopo aver applicato le protezioni del punto 3. Se la versione nuova non funziona, torna alla precedente. Per farlo subito: `sudo tvbox-aggiorna`.

Installando TvBoxEight permetti a questo repository di aggiornare il tuo mini PC. Se preferisci farlo a mano, disattiva il controllo notturno con `sudo systemctl disable --now tvbox-notte.timer`. Quel comando ferma anche la parte notturna che riavvia i programmi dopo gli aggiornamenti di Debian.

## Sicurezza e privacy

- Il firewall lascia entrare solo SSH, l'invio dal telefono e il nome `tvbox.local`, e solo dalla rete di casa.
- Un telefono si collega solo mentre sulla TV è aperto "Invia dal telefono". Da lì puoi anche scollegarli tutti. Un telefono collegato comanda la TV come il telecomando, compresi riavvio e spegnimento.
- L'app installa solo aggiornamenti con la stessa firma. Il mini PC installa solo pacchetti firmati con la chiave del progetto.
- Chi entra in una partita dei giochi non è collegato alla TV: può solo giocare, e solo finché la partita è aperta. Nella partita entra chi ha il codice mostrato sulla TV.
- **Telefono e TV si parlano senza cifratura:** usa un Wi-Fi con una buona password e non aprire porte del modem verso il mini PC.
- Web Video Caster, se lo scegli, usa una pagina `http` esterna, che riceve il permesso di parlare con la rete di casa.
- Il progetto non raccoglie dati e non ha server propri. Si collega a YouTube, a SponsorBlock (che riceve solo una parte dell'impronta dell'ID del video), a GitHub per gli aggiornamenti e a Cloudflare solo per il test di internet.

## Com'è fatto

| Cartella | Contenuto |
|---|---|
| `salotto-ext` | Estensione di Chromium: menu, tastiera, telecomando, adattamenti di YouTube |
| `tvbox-deploy/salotto-yt` | Servizio Python: prepara i video con yt-dlp, comanda mpv, riceve i link dal telefono, apre i file da USB, gestisce i giochi |
| `tvbox-deploy` | Installazione, protezioni, aggiornamenti e riposo |
| `android-app` | App Android in Java, senza librerie esterne |
| `tests` | Prove automatiche dei giochi e del pannello dei file |
| `docs` | Manuale di Debian e schermate |

"Salotto" era il primo nome del progetto ed è rimasto in alcuni file.

```
Telefono ──link──▶ salotto-yt (porta 7790) ──▶ mpv ──▶ TV
Telefono ──telecomando──▶ salotto-yt ──▶ tastiera e mouse virtuali (uinput) ──▶ TV
Telecomando ──▶ keyd ──▶ estensione ──▶ salotto-yt (porta 7788, solo interna)
Telefoni degli amici ──pagina di gioco──▶ salotto-yt (porta 7790) ◀── pannello "Giochi" dell'estensione
```

**Prove automatiche** (serve solo Python):

```bash
python -m unittest discover tests
```

**Compilare l'app** (servono Python, JDK 17 o successivo e Android SDK 35, con `ANDROID_HOME` impostata):

```bash
python android-app/build.py
```

La prima volta crea una tua chiave di firma. Un'app compilata da te non può aggiornare quella pubblicata qui, né il contrario: va prima disinstallata.

## Problemi comuni

- **L'app non trova la TV:** il telefono deve usare il Wi-Fi di casa, non la rete ospiti né una VPN.
- **"Il video non si apre":** il link è scaduto, protetto o non è un link diretto. Prova a riaprire il video e a inviarlo di nuovo.
- **La chiavetta non compare in "USB e file":** premi **Aggiorna**; se non basta, aggiorna il mini PC (serve `udisks2`, che arriva con la 1.14.0) e prova un'altra porta USB.
- **Nessun audio:** premi "Sistema audio" nel menu.
- **YouTube non parte più in mpv:** di solito basta aggiornare yt-dlp, con `sudo yt-dlp -U`.
- **Schermo nero o immagine a scatti:** vedi il capitolo 13 del [manuale](docs/manuale-debian.md).

## Note

TvBoxEight è un progetto personale, non collegato a Google, YouTube, SponsorBlock o Web Video Caster. Riproduce i video fuori dal lettore di YouTube e salta la pubblicità: questo può violare i Termini di servizio di YouTube. Usalo solo con contenuti che hai il diritto di vedere.

Si basa su [Debian](https://www.debian.org), [Chromium](https://www.chromium.org), [mpv](https://mpv.io), [yt-dlp](https://github.com/yt-dlp/yt-dlp), [cage](https://github.com/cage-kiosk/cage), [keyd](https://github.com/rvaiya/keyd) e [SponsorBlock](https://sponsor.ajay.app).

Licenza [MIT](LICENSE).

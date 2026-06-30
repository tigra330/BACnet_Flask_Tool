# BACnet Flask Tool

Kleines Webtool für Linux/NanoPi/Raspberry Pi, um mit dem `bacnet-stack` BACnet/IP-Geräte zu scannen, EDE-Dateien zu erzeugen und IO-Punkte zu lesen/schreiben.

Das Tool nutzt **nicht BAC0**, sondern ruft die bewährten `bacnet-stack`-Programme auf:

- `bacwi` für Device-Scan
- `bacrp` für ReadProperty
- `bacwp` für WriteProperty

## Voraussetzungen

Der `bacnet-stack` muss bereits gebaut sein:

```bash
sudo apt update
sudo apt install -y git build-essential make gcc python3 python3-venv unzip

cd ~
git clone https://github.com/bacnet-stack/bacnet-stack.git
cd ~/bacnet-stack
make clean all
```

Test:

```bash
cd ~/bacnet-stack
export BACNET_IFACE=enp7s0
export BACNET_IP_PORT=47808
./bin/bacwi -1
```

## Installation des Flask-Tools

```bash
cd ~
unzip bacnet_flask_tool.zip
cd bacnet_flask_tool

chmod +x install.sh
./install.sh
```

Start:

```bash
source venv/bin/activate
python app.py
```

Dann im Browser öffnen:

```text
http://IP-DES-GERÄTS:5000
```

Beispiel lokal:

```text
http://192.168.2.147:5000
```

## Bedienung

1. Auf der Startseite `Stack-Verzeichnis`, `Interface` und `BACnet-Port` einstellen.
2. `Scan starten` klicken.
3. In der Geräteliste ein Device öffnen.
4. Im Device-Menü:
   - Device-Infos lesen
   - EDE-Datei erzeugen
   - IO-Punkte lesen
   - Binary Outputs / Analog Values schreiben

## Wichtiger Hinweis zum Schreiben

Beim Schreiben auf `binaryOutput`, `analogOutput`, `binaryValue` oder `analogValue` können reale Anlagenzustände verändert werden.

Nur sichere Test-Ausgänge verwenden.

## Port 47808

BACnet/IP nutzt UDP-Port `47808`. Es sollte nur ein BACnet-Tool gleichzeitig aktiv sein.

Prüfen:

```bash
sudo ss -lunp | grep 47808
```

Node-RED bei Bedarf stoppen:

```bash
sudo systemctl stop nodered
```


## Version 2 Hinweis

Diese Version enthält einen robusteren `objectList`-Parser für bacnet-stack-Ausgaben mit Bindestrichen, z. B.:

```text
(analog-input, 0)
(binary-output, 7)
```

Zusätzlich gibt es im Device-Menü den Punkt **ObjectList Debug**. Dort sieht man:

- rohe `bacrp`-Ausgabe der Property `objectList`
- geparste Objekte
- IO-Fallback per Probe der Instanzen 0–31

Wenn die IO-Liste leer bleibt, auf **ObjectList Debug** öffnen und die Roh-Ausgabe prüfen.


## Version 3 Hinweis

Die IO-Seite wurde verbessert:

- Schreiben erfolgt per AJAX ohne Seitenreload.
- Die IO-Liste springt nach dem Schreiben nicht mehr nach oben.
- Eingänge (`analogInput` und `binaryInput`) werden automatisch aktualisiert.
- Das Aktualisierungsintervall ist auf der IO-Seite einstellbar.
- Über **Jetzt aktualisieren** können alle sichtbaren IO-Werte manuell neu gelesen werden.
# BACnet_Flask_Tool

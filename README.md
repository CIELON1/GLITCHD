# GLITCHD Desktop 1.0 Preview — Windows x64

To jest **projekt budowania instalatora**, nie gotowy ani podpisany EXE.
Windows 10 2004 (build 19041) / Windows 11 x64. Instalator docelowo zawiera aplikację i zależności, bez konieczności instalacji Pythona przez odbiorcę.

## Budowanie w GitHub Actions (również z Linuksa)

1. Rozpakuj ZIP. Utwórz własne puste repozytorium GitHub (może być prywatne).
2. Wgraj wszystkie pliki z katalogu projektu, razem z ukrytym katalogiem `.github` (najłatwiej przez git). Przykładowo:

   ```bash
   git init -b main
   git add .
   git commit -m "GLITCHD Windows build"
   git remote add origin https://github.com/TWOJ_LOGIN/TWOJE_REPO.git
   git push -u origin main
   ```

3. Actions → Build GLITCHD for Windows → Run workflow (na gałęzi domyślnej).
4. Po udanym przebiegu otwórz jego stronę i pobierz artefakt `GLITCHD-Windows-x64-unsigned`. Zawiera `GLITCHD-Setup.exe` oraz SHA256.txt. GitHub może stosować limity lub opłaty zależne od planu.

## Budowanie lokalnie na Windows

Na komputerze deweloperskim potrzebny jest Python 3.12 x64 i Inno Setup 6.3+ lub 7. Pobierz z oficjalnych stron python.org i jrsoftware.org. Otwórz projekt w PowerShell i uruchom `./Build-Windows.ps1` w środowisku, które dopuszcza uruchamianie własnych skryptów deweloperskich. Nie zmieniaj zasad ochrony systemu, jeśli skrypt jest blokowany; skorzystaj z CI.

Wynik: `release/GLITCHD-Setup.exe`. Test importów, renderowania panelu Qt i ciszy DSP jest obowiązkowy przed zbudowaniem instalatora. Nie jest testem prawdziwego WASAPI ani DXGI.

## Podpis cyfrowy / Smart App Control

Automatyczny build produkuje **niepodpisany** instalator testowy. Windows może go zablokować nawet przy poprawnym pakowaniu. Nie wyłączaj Smart App Control ani Defendera. Aby uzyskać zaufaną wersję dystrybucyjną, potrzebna jest legalna usługa Authenticode z weryfikacją tożsamości wydawcy (np. Microsoft Artifact Signing, jeśli dostępna dla wydawcy, lub zaufany certyfikat code signing). Podpisz aplikację i wszystkie wymagające podpisu pliki PE w `dist/GLITCHD` po bundlowaniu, następnie skompiluj Inno Setup z `/DSignRelease` i skonfigurowanym `releaseSigner` według dokumentacji SignTool Inno Setup. Podpisz z timestampem i zweryfikuj podpisy instalatora, deinstalatora i zainstalowanych binariów. Nie używaj prywatnych kluczy w repozytorium. Samopodpisany certyfikat nie rozwiązuje problemu zaufania Smart App Control. Podpis też nie jest gwarancją akceptacji przez wszystkie mechanizmy bezpieczeństwa.

## Korzystanie (po udanej instalacji z zaufanego wydania)

Menu Start → GLITCHD. Wybierz kolory i START. STOP lub zamknięcie panelu zatrzymuje nakładkę. Ustawienia i log są w `%LOCALAPPDATA%\GLITCHD\data`; deinstalacja zachowuje je. Program instaluje się dla bieżącego użytkownika do `%LOCALAPPDATA%\Programs\GLITCHD`, bez administratora, bez usługi i autostartu. Deinstalacja w Ustawienia → Aplikacje.

Dźwięk: WASAPI loopback aktualnego domyślnego wyjścia, po zmianie urządzenia STOP/START. Domyślnie kolorowe fragmenty na przezroczystej nakładce. Opcjonalne eksperymentalne DXGI (jeden monitor, SDR): próba deformacji przechwyconego obrazu; nie jest shaderem kompozytora. Nie działa z gwarancją w HDR, exclusive fullscreen, chronionych treściach, grach z antycheatem ani na wielu monitorach. Nie wstrzykuje DLL. Nie zapisuje i nie wysyła dźwięku ani obrazu. Loguje błędy i nazwy urządzeń lokalnie.

## Status i źródła

Kod oparty na wcześniejszym GLITCHD Windows Preview, zachowane DSP i efekty; zmieniono pakowanie i lokalizację ustawień. Składnia i syntetyczne sygnały sprawdzone na Linuksie. Kompilacja PE, instalacja oraz integracja z rzeczywistym Windows jeszcze niezweryfikowane. Nie obiecujemy identyczności z Hyprlandem.

Biblioteki: Python, NumPy, PySide6 (Qt), PyAudioWPatch, DXcam, PyInstaller. Przy publicznej dystrybucji zachowaj licencje i spełnij wymagania licencji użytych bibliotek, w tym LGPL Qt/PySide6. Projekt nie zawiera certyfikatu, kluczy ani sekretów.

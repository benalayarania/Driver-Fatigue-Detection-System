import cv2
import numpy as np
import mediapipe as mp
import time
import os
import sys
import urllib.request
from collections import deque
from scipy.spatial import distance as dist

# ── Tentative import pygame ──
try:
    import pygame
    pygame.mixer.init()
    SOUND_AVAILABLE = True
except ImportError:
    SOUND_AVAILABLE = False
    print("[INFO] pygame absent — alertes sonores désactivées.")

# ── Nouvelle API MediaPipe Tasks ──
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision


# ─────────────────────────────────────────────────────────────────────────────
# TÉLÉCHARGEMENT AUTOMATIQUE DU MODÈLE
# ─────────────────────────────────────────────────────────────────────────────

MODEL_PATH = "face_landmarker.task"
MODEL_URL  = (
    "https://storage.googleapis.com/mediapipe-models/"
    "face_landmarker/face_landmarker/float16/1/face_landmarker.task"
)

def telecharger_modele():
    if os.path.exists(MODEL_PATH):
        print(f"[INFO] Modèle trouvé : {MODEL_PATH}")
        return
    print("[INFO] Téléchargement du modèle MediaPipe (~30 MB)...")
    try:
        def progression(count, taille_bloc, taille_totale):
            if taille_totale > 0:
                pct = int(count * taille_bloc * 100 / taille_totale)
                print(f"\r  {min(pct, 100)}%", end="", flush=True)
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH, reporthook=progression)
        print("\n[INFO] Modèle téléchargé avec succès.")
    except Exception as e:
        print(f"\n[ERREUR] Téléchargement échoué : {e}")
        print("  Téléchargez manuellement :")
        print(f"  {MODEL_URL}")
        print(f"  → Placez le fichier 'face_landmarker.task' dans : {os.getcwd()}")
        sys.exit(1)


# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTES
# ─────────────────────────────────────────────────────────────────────────────

EAR_SEUIL_FAIBLE    = 0.25
EAR_SEUIL_MOYEN     = 0.20
EAR_SEUIL_CRITIQUE  = 0.15
EAR_FRAMES_ALERTE   = 20

MAR_SEUIL_BAILLEMENT = 0.65
MAR_FRAMES_BAILLEMENT = 15

HEAD_TILT_SEUIL = 25

NIVEAU_NORMAL   = 0
NIVEAU_FAIBLE   = 1
NIVEAU_MOYEN    = 2
NIVEAU_CRITIQUE = 3

COULEUR_NORMAL   = (0, 200, 0)
COULEUR_FAIBLE   = (0, 200, 255)
COULEUR_MOYEN    = (0, 120, 255)
COULEUR_CRITIQUE = (0, 0, 255)

# ── Indices landmarks (identiques à l'ancien FaceMesh) ──
OEIL_GAUCHE = [33, 160, 158, 133, 153, 144]
OEIL_DROIT  = [362, 385, 387, 263, 373, 380]
BOUCHE      = [61, 291, 39, 181, 0, 17, 269, 405]


# ─────────────────────────────────────────────────────────────────────────────
# FONCTIONS DE CALCUL
# ─────────────────────────────────────────────────────────────────────────────

def calculer_ear(landmarks, indices, w, h):
    """Eye Aspect Ratio — mesure l'ouverture des paupières."""
    pts = [np.array([landmarks[i].x * w, landmarks[i].y * h]) for i in indices]
    A = dist.euclidean(pts[1], pts[5])
    B = dist.euclidean(pts[2], pts[4])
    C = dist.euclidean(pts[0], pts[3])
    return (A + B) / (2.0 * C) if C > 0 else 0.0


def calculer_mar(landmarks, w, h):
    """Mouth Aspect Ratio — détecte les bâillements."""
    pts = [np.array([landmarks[i].x * w, landmarks[i].y * h]) for i in BOUCHE]
    A = dist.euclidean(pts[2], pts[6])
    B = dist.euclidean(pts[3], pts[7])
    C = dist.euclidean(pts[4], pts[5])
    D = dist.euclidean(pts[0], pts[1])
    return (A + B + C) / (3.0 * D) if D > 0 else 0.0


def calculer_inclinaison(landmarks, w, h):
    """Inclinaison latérale de la tête en degrés."""
    g  = landmarks[33];  d  = landmarks[263]
    gx, gy = g.x * w, g.y * h
    dx, dy = d.x * w, d.y * h
    return abs(np.degrees(np.arctan2(dy - gy, dx - gx)))


def classifier_fatigue(ear, mar, inclinaison, frames_yeux, frames_baillement, hist_ear):
    """Retourne (niveau, [raisons])."""
    raisons = []
    score   = 0
    ear_moy = np.mean(hist_ear) if hist_ear else ear

    # ── Yeux ──
    if frames_yeux >= EAR_FRAMES_ALERTE * 2:
        score += 3; raisons.append("Yeux fermés prolongé")
    elif frames_yeux >= EAR_FRAMES_ALERTE:
        score += 2; raisons.append("Yeux semi-fermés")
    elif ear < EAR_SEUIL_FAIBLE:
        score += 1; raisons.append("EAR faible")

    if ear_moy < EAR_SEUIL_MOYEN:
        score += 2; raisons.append("EAR moyen bas")
    elif ear_moy < EAR_SEUIL_FAIBLE:
        score += 1

    # ── Bâillement ──
    if frames_baillement >= MAR_FRAMES_BAILLEMENT:
        score += 2; raisons.append("Bâillement détecté")

    # ── Tête ──
    if inclinaison > HEAD_TILT_SEUIL * 1.5:
        score += 2; raisons.append("Inclinaison critique")
    elif inclinaison > HEAD_TILT_SEUIL:
        score += 1; raisons.append("Tête inclinée")

    if score >= 5: return NIVEAU_CRITIQUE, raisons
    if score >= 3: return NIVEAU_MOYEN,    raisons
    if score >= 1: return NIVEAU_FAIBLE,   raisons
    return NIVEAU_NORMAL, raisons


# ─────────────────────────────────────────────────────────────────────────────
# ALERTE SONORE
# ─────────────────────────────────────────────────────────────────────────────

def beep(freq=880, duree_ms=300):
    if SOUND_AVAILABLE:
        try:
            sr  = 44100
            t   = np.linspace(0, duree_ms / 1000, int(sr * duree_ms / 1000), False)
            arr = (np.sin(2 * np.pi * freq * t) * 32767).astype(np.int16)
            son = pygame.sndarray.make_sound(np.column_stack([arr, arr]))
            son.play()
        except Exception:
            pass
    elif sys.platform == "win32":
        try:
            import winsound
            winsound.Beep(freq, duree_ms)
        except Exception:
            pass


# ─────────────────────────────────────────────────────────────────────────────
# AFFICHAGE HUD
# ─────────────────────────────────────────────────────────────────────────────

def dessiner_hud(frame, ear, mar, inclinaison, niveau, raisons,
                 frames_yeux, nb_alertes, fps):
    h, w   = frame.shape[:2]
    overlay = frame.copy()
    cv2.rectangle(overlay, (0, 0), (285, h), (10, 10, 10), -1)
    cv2.addWeighted(overlay, 0.72, frame, 0.28, 0, frame)

    coul = {
        NIVEAU_NORMAL:   COULEUR_NORMAL,
        NIVEAU_FAIBLE:   COULEUR_FAIBLE,
        NIVEAU_MOYEN:    COULEUR_MOYEN,
        NIVEAU_CRITIQUE: COULEUR_CRITIQUE,
    }[niveau]

    label = {
        NIVEAU_NORMAL:   "NORMAL",
        NIVEAU_FAIBLE:   "FATIGUE FAIBLE",
        NIVEAU_MOYEN:    "FATIGUE MOYENNE",
        NIVEAU_CRITIQUE: "DANGER CRITIQUE",
    }[niveau]

    # ── En-tête ──
    cv2.putText(frame, "DETECTION SOMNOLENCE",
                (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (170, 170, 170), 1)
    cv2.line(frame, (10, 36), (275, 36), (55, 55, 55), 1)

    # ── Métriques ──
    y = 62

    def ligne(lb, val, c=(200, 200, 200)):
        nonlocal y
        cv2.putText(frame, f"{lb}:", (12, y),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.43, (130, 130, 130), 1)
        cv2.putText(frame, val,      (145, y),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, c, 1)
        y += 24

    c_ear = (COULEUR_CRITIQUE if ear < EAR_SEUIL_CRITIQUE else
             COULEUR_MOYEN    if ear < EAR_SEUIL_MOYEN    else
             COULEUR_FAIBLE   if ear < EAR_SEUIL_FAIBLE   else COULEUR_NORMAL)

    ligne("EAR",         f"{ear:.3f}", c_ear)
    ligne("MAR",         f"{mar:.3f}",
          COULEUR_MOYEN if mar > MAR_SEUIL_BAILLEMENT else (200, 200, 200))
    ligne("Inclinaison", f"{inclinaison:.1f}°",
          COULEUR_MOYEN if inclinaison > HEAD_TILT_SEUIL else (200, 200, 200))
    ligne("Yeux fermés", f"{frames_yeux} fr")
    ligne("Alertes",     str(nb_alertes))
    ligne("FPS",         f"{fps:.1f}")

    # ── Barre EAR ──
    y += 3
    cv2.putText(frame, "EAR", (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (100, 100, 100), 1)
    bw = 190
    cv2.rectangle(frame, (48, y - 9), (48 + bw, y + 3), (45, 45, 45), -1)
    fill = int(min(ear / 0.4, 1.0) * bw)
    cv2.rectangle(frame, (48, y - 9), (48 + fill, y + 3), c_ear, -1)
    y += 22

    # ── Séparateur ──
    cv2.line(frame, (10, y), (275, y), (55, 55, 55), 1)
    y += 14

    # ── Niveau ──
    cv2.putText(frame, "NIVEAU :", (12, y),
                cv2.FONT_HERSHEY_SIMPLEX, 0.42, (130, 130, 130), 1)
    y += 20
    cv2.rectangle(frame, (10, y - 14), (275, y + 8), coul, -1)
    cv2.putText(frame, label, (14, y),
                cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 0, 0), 2)
    y += 28

    # ── Raisons ──
    if raisons:
        cv2.line(frame, (10, y), (275, y), (55, 55, 55), 1)
        y += 14
        cv2.putText(frame, "Signes :", (12, y),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.38, (130, 130, 130), 1)
        y += 17
        for r in raisons[:4]:
            cv2.putText(frame, f"  {r}", (12, y),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.37, coul, 1)
            y += 17

    # ── Bannière critique clignotante ──
    if niveau == NIVEAU_CRITIQUE and int(time.time() * 2) % 2 == 0:
        cv2.rectangle(frame, (285, 0), (w, 55), (0, 0, 160), -1)
        cv2.putText(frame, "  ARRET IMMEDIAT REQUIS !",
                    (295, 35), cv2.FONT_HERSHEY_DUPLEX, 0.7, (255, 255, 255), 2)
    elif niveau == NIVEAU_MOYEN:
        cv2.rectangle(frame, (285, 0), (w, 45), (0, 70, 160), -1)
        cv2.putText(frame, "  Prevoyez une pause",
                    (295, 29), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (255, 255, 255), 1)
    elif niveau == NIVEAU_FAIBLE:
        cv2.rectangle(frame, (285, 0), (w, 42), (0, 110, 110), -1)
        cv2.putText(frame, "  Premiers signes de fatigue",
                    (295, 27), cv2.FONT_HERSHEY_SIMPLEX, 0.57, (255, 255, 255), 1)

    # ── Touches ──
    cv2.putText(frame, "q: quitter  |  r: reset",
                (w - 215, h - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (70, 70, 70), 1)
    return frame


def dessiner_yeux(frame, landmarks, w, h, coul):
    for indices in [OEIL_GAUCHE, OEIL_DROIT]:
        pts = np.array(
            [(int(landmarks[i].x * w), int(landmarks[i].y * h)) for i in indices],
            dtype=np.int32
        )
        cv2.polylines(frame, [pts], True, coul, 1, cv2.LINE_AA)


# ─────────────────────────────────────────────────────────────────────────────
# CLASSE PRINCIPALE
# ─────────────────────────────────────────────────────────────────────────────

class SystemeDetectionSomnolence:

    def __init__(self, source_camera=0):
        self.source_camera = source_camera

        # ── Création du FaceLandmarker (nouvelle API Tasks) ──
        base_options = mp_python.BaseOptions(model_asset_path=MODEL_PATH)
        options = mp_vision.FaceLandmarkerOptions(
            base_options=base_options,
            num_faces=1,
            min_face_detection_confidence=0.6,
            min_face_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self.landmarker = mp_vision.FaceLandmarker.create_from_options(options)

        # ── État ──
        self.frames_yeux      = 0
        self.frames_baillement = 0
        self.nb_alertes        = 0
        self.derniere_alerte   = 0.0
        self.delai_alerte      = 3.0
        self.hist_ear          = deque(maxlen=30)

        # ── FPS ──
        self.fps         = 0.0
        self.frame_count = 0
        self.t_prev      = time.time()

        print("\n" + "=" * 58)
        print("  SYSTÈME DE DÉTECTION DE SOMNOLENCE")
        print("=" * 58)
        print(f"  MediaPipe Tasks API  ✓")
        print(f"  Modèle               : {MODEL_PATH}")
        print(f"  EAR seuils           : {EAR_SEUIL_FAIBLE} / {EAR_SEUIL_MOYEN} / {EAR_SEUIL_CRITIQUE}")
        print("=" * 58)
        print("  [q] Quitter   [r] Réinitialiser\n")

    # ──────────────────────────────────────────────────────────
    def _fps(self):
        self.frame_count += 1
        now = time.time()
        if now - self.t_prev >= 1.0:
            self.fps = self.frame_count / (now - self.t_prev)
            self.frame_count = 0
            self.t_prev = now
        return self.fps

    # ──────────────────────────────────────────────────────────
    def _alerte(self, niveau):
        now = time.time()
        if now - self.derniere_alerte < self.delai_alerte:
            return
        if niveau == NIVEAU_FAIBLE:
            self.delai_alerte = 10.0
            print("[ALERTE FAIBLE]   Premiers signes. Envisagez une pause.")
            beep(600, 200)
        elif niveau == NIVEAU_MOYEN:
            self.delai_alerte = 6.0
            print("[ALERTE MOYENNE]  Fatigue significative ! Prévoyez un arrêt.")
            beep(880, 350); time.sleep(0.12); beep(880, 350)
        elif niveau == NIVEAU_CRITIQUE:
            self.delai_alerte = 3.0
            print("[DANGER CRITIQUE] ARRÊT IMMÉDIAT REQUIS !")
            for _ in range(4):
                beep(1200, 280); time.sleep(0.08)
        self.nb_alertes     += 1
        self.derniere_alerte = now

    # ──────────────────────────────────────────────────────────
    def _reset(self):
        self.frames_yeux = self.frames_baillement = self.nb_alertes = 0
        self.hist_ear.clear()
        print("[INFO] Compteurs réinitialisés.")

    # ──────────────────────────────────────────────────────────
    def lancer(self):
        cap = cv2.VideoCapture(self.source_camera)
        if not cap.isOpened():
            print(f"[ERREUR] Caméra {self.source_camera} inaccessible.")
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH,  640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS,          30)
        print("[INFO] Caméra ouverte. Détection en cours...\n")

        while True:
            ret, frame = cap.read()
            if not ret:
                print("[ERREUR] Lecture caméra impossible.")
                break

            frame = cv2.flip(frame, 1)
            h, w  = frame.shape[:2]
            fps   = self._fps()

            # ── Conversion pour MediaPipe Tasks ──
            rgb    = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            result = self.landmarker.detect(mp_img)

            ear = 0.30; mar = 0.0; inclinaison = 0.0
            niveau = NIVEAU_NORMAL; raisons = []

            if result.face_landmarks:
                lm = result.face_landmarks[0]   # liste de NormalizedLandmark

                ear_g = calculer_ear(lm, OEIL_GAUCHE, w, h)
                ear_d = calculer_ear(lm, OEIL_DROIT,  w, h)
                ear   = (ear_g + ear_d) / 2.0
                self.hist_ear.append(ear)

                mar         = calculer_mar(lm, w, h)
                inclinaison = calculer_inclinaison(lm, w, h)

                # ── Compteurs ──
                if ear < EAR_SEUIL_MOYEN:
                    self.frames_yeux += 1
                else:
                    self.frames_yeux = max(0, self.frames_yeux - 2)

                if mar > MAR_SEUIL_BAILLEMENT:
                    self.frames_baillement += 1
                else:
                    self.frames_baillement = max(0, self.frames_baillement - 1)

                niveau, raisons = classifier_fatigue(
                    ear, mar, inclinaison,
                    self.frames_yeux, self.frames_baillement,
                    self.hist_ear
                )

                coul_oeil = {
                    NIVEAU_NORMAL:   COULEUR_NORMAL,
                    NIVEAU_FAIBLE:   COULEUR_FAIBLE,
                    NIVEAU_MOYEN:    COULEUR_MOYEN,
                    NIVEAU_CRITIQUE: COULEUR_CRITIQUE,
                }[niveau]
                dessiner_yeux(frame, lm, w, h, coul_oeil)

                if niveau > NIVEAU_NORMAL:
                    self._alerte(niveau)

            else:
                self.frames_yeux = 0
                self.frames_baillement = 0
                cv2.putText(frame, "Visage non détecté",
                            (295, h // 2), cv2.FONT_HERSHEY_SIMPLEX,
                            0.75, (80, 80, 220), 2)

            frame = dessiner_hud(frame, ear, mar, inclinaison, niveau,
                                 raisons, self.frames_yeux, self.nb_alertes, fps)

            cv2.imshow("Détection Somnolence — ISMAI Kairouan", frame)

            k = cv2.waitKey(1) & 0xFF
            if k == ord('q'):
                print("\n[INFO] Arrêt demandé.")
                break
            elif k == ord('r'):
                self._reset()

        cap.release()
        cv2.destroyAllWindows()
        self.landmarker.close()
        print("[INFO] Système arrêté proprement.")


# ─────────────────────────────────────────────────────────────────────────────
# POINT D'ENTRÉE
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Vérification
    for lib in ["cv2", "mediapipe", "numpy", "scipy"]:
        try:
            __import__(lib)
        except ImportError:
            print(f"[ERREUR] Bibliothèque manquante : {lib}")
            print("  pip install opencv-python mediapipe numpy scipy pygame")
            sys.exit(1)

    print(f"OpenCV    : {cv2.__version__}")
    print(f"MediaPipe : {mp.__version__}")
    print(f"NumPy     : {np.__version__}")

    # Téléchargement automatique du modèle si absent
    telecharger_modele()

    # Lancement
    systeme = SystemeDetectionSomnolence(source_camera=0)
    systeme.lancer()

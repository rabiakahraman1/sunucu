from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from datetime import datetime
import logging
import time

# --- LOGLAMA AYARLARI ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("yarisma_sunucusu.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("SARGE_Sunucu")

app = FastAPI(title="SARGE Yarışma Sunucusu Emülatörü")

# Tarayıcı haritasının sunucuyla konuşabilmesi için CORS izni
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

oturum_acik_mi = False
son_telemetri_zamanlari = {}
hss_aktif_mi = False

# --- YARDIMCI FONKSİYONLAR ---
def get_server_time_dict():
    now = datetime.utcnow()
    return {
        "gun": now.day,
        "saat": now.hour,
        "dakika": now.minute,
        "saniye": now.second,
        "milisaniye": int(now.microsecond / 1000)
    }

# --- VERİ MODELLERİ (JSON ŞABLONLARI) ---
class GirisBilgisi(BaseModel):
    kadi: str
    sifre: str

class SaatBilgisi(BaseModel):
    saat: int
    dakika: int
    saniye: int
    milisaniye: int

class TelemetriVerisi(BaseModel):
    takim_numarasi: int
    iha_enlem: float
    iha_boylam: float
    iha_irtifa: float
    iha_dikilme: float
    iha_yonelme: float
    iha_yatis: float
    iha_hiz: float
    iha_batarya: float
    iha_otonom: int
    iha_kilitlenme: int
    hedef_merkez_X: int
    hedef_merkez_Y: int
    hedef_genislik: int
    hedef_yukseklik: int
    gps_saati: SaatBilgisi

class KilitlenmeBilgisi(BaseModel):
    kilitlenmeBitisZamani: SaatBilgisi
    otonom_kilitlenme: int

class KamikazeBilgisi(BaseModel):
    kamikazeBaslangicZamani: SaatBilgisi
    kamikazeBitisZamani: SaatBilgisi
    qrMetni: str

# --- GÜVENLİK BEKÇİSİ (MIDDLEWARE) ---
@app.middleware("http")
async def guvenlik_ve_log_kontrolu(request: Request, call_next):
    global oturum_acik_mi
    baslangic = time.time()

    izinli_yollar = ["/api/giris", "/docs", "/openapi.json", "/api/oturum_durumu"]
    if request.url.path not in izinli_yollar and not oturum_acik_mi:
        logger.warning(f"401 Firlatildi - Yetkisiz erisim: {request.url.path}")
        return JSONResponse(
            status_code=401,
            content={"hata": "Kimliksiz erisim denemesi. Oturum acmaniz gerekmektedir."}
        )

    response = await call_next(request)
    sure = (time.time() - baslangic) * 1000
    
    # EĞER İSTEK "/api/oturum_durumu" İSE LOGA YAZDIRMA (Terminal kirlenmesin)
    if request.url.path != "/api/oturum_durumu":
        logger.info(f"{request.method} {request.url.path} - Durum: {response.status_code} - Sure: {sure:.2f}ms")
        
    return response

# --- API UÇ NOKTALARI ---

@app.post("/api/giris")
async def giris_yap(bilgiler: GirisBilgisi):
    global oturum_acik_mi
    if bilgiler.kadi == "takimkadi" and bilgiler.sifre == "takimsifresi":
        oturum_acik_mi = True
        return 1
    raise HTTPException(status_code=400, detail="Hatali giris")
    
@app.get("/api/oturum_durumu", include_in_schema=False)
async def oturum_kontrolu():
    return {"oturum_acik_mi": oturum_acik_mi}

@app.get("/api/sunucusaati")
async def sunucu_saati():
    return get_server_time_dict()

@app.post("/api/telemetri_gonder")
async def telemetri_al(telemetri: TelemetriVerisi):
    su_an = time.time()
    takim = telemetri.takim_numarasi
    
    # Takımın önceki paket zamanını kontrol et
    if takim in son_telemetri_zamanlari:
        gecen_sure = su_an - son_telemetri_zamanlari[takim]
        
        # Saniyede 2 paketten fazla mı? (İki paket arası 0.5 saniyeden kısa mı?)
        if gecen_sure < 0.5:
            logger.warning(f"HIZ SINIRI ASILDI! Takim {takim} - Gecen sure: {gecen_sure:.3f} sn")
            # Haberleşme dokümanına göre 400 kodu ve sadece 3 dönmeli
            return JSONResponse(status_code=400, content=3)
    
    # Zamanı güncelle
    son_telemetri_zamanlari[takim] = su_an
    
    # Başarılıysa diğer takımların simüle edilmiş konumlarını dön
    return {
        "sunucusaati": get_server_time_dict(),
        "konumBilgileri": [
            {
                "takim_numarasi": 2,
                "iha_enlem": 41.5100,
                "iha_boylam": 36.1183,
                "iha_irtifa": 40.0,
                "iha_dikilme": 5.0,
                "iha_yonelme": 180.0,
                "iha_yatis": 0.0,
                "iha_hizi": 35.0,
                "zaman_farki": 120
            }
        ]
    }

@app.post("/api/kilitlenme_bilgisi")
async def kilitlenme_kaydet(bilgi: KilitlenmeBilgisi):
    su_an = datetime.utcnow()
    
    bitis_zamani = datetime(
        year=su_an.year, 
        month=su_an.month, 
        day=su_an.day, 
        hour=bilgi.kilitlenmeBitisZamani.saat, 
        minute=bilgi.kilitlenmeBitisZamani.dakika, 
        second=bilgi.kilitlenmeBitisZamani.saniye, 
        microsecond=bilgi.kilitlenmeBitisZamani.milisaniye * 1000
    )
    
    fark = (su_an - bitis_zamani).total_seconds()
    
    # Geç kalmış paket: 400 Bad Request fırlat!
    if fark > 2.0:
        logger.warning(f"GECIKMELI KILITLENME REDDEDILDI! Gecikme: {fark:.2f} sn")
        return JSONResponse(
            status_code=400, 
            content={"mesaj": f"Kilitlenme basarisiz: {fark:.2f} saniye gecikme ile 2 saniye kurali ihlal edildi!", "durum": 0}
        )
        
    # Gelecekten gelen hatalı paket: 400 Bad Request fırlat!
    elif fark < 0:
        logger.warning(f"HATALI ZAMAN DAMGASI! Gelecekten paket geldi. Fark: {fark:.2f} sn")
        return JSONResponse(
            status_code=400, 
            content={"mesaj": "Kilitlenme basarisiz: Gecersiz zaman damgasi (Gelecek zaman)", "durum": 0}
        )
        
    logger.info(f"KILITLENME BASARILI! Gecikme: {fark:.2f} sn, Otonom: {bilgi.otonom_kilitlenme}")
    return {"mesaj": "Kilitlenme basarili", "durum": 1}

@app.post("/api/kamikaze_bilgisi")
async def kamikaze_kaydet(bilgi: KamikazeBilgisi):
    return {"mesaj": "Kamikaze bilgisi alindi"}

@app.get("/api/qr_koordinati")
async def qr_koordinati_ver():
    # PX4 SITL (Zürih) başlangıç noktasına yakın yer hedefi koordinatı
    # Haberleşme dökümanı madde 10'a uygun format [cite: 239, 240]
    return {
        "qrEnlem": 47.398290, 
        "qrBoylam": 8.546300
    }

@app.get("/api/hss_koordinatlari")
async def hss_koordinatlari_ver():
    global hss_aktif_mi
    
    if not hss_aktif_mi:
        return {
            "sunucusaati": get_server_time_dict(),
            "hss_koordinat_bilgileri": []
        }
        
    return {
        "sunucusaati": get_server_time_dict(),
        "hss_koordinat_bilgileri": [
            {
                "id": 1,
                "hssEnlem": 47.397300, # Alttaki çember uçaklara (merkeze/kuzeye) doğru çekildi
                "hssBoylam": 8.545600,
                "hssYaricap": 60       
            },
            {
                "id": 2,
                "hssEnlem": 47.397400, # Sağdaki çember, rakip uçağın alanından sağa doğru (doğuya) kaydırıldı
                "hssBoylam": 8.548500,
                "hssYaricap": 40       
            }
        ]
    }
    
@app.get("/hakem/hss_tetikle")
async def hss_tetikle():
    global hss_aktif_mi
    hss_aktif_mi = not hss_aktif_mi
    durum = "AKTIF (KIRMIZI ALANLAR ACIK)" if hss_aktif_mi else "PASIF (ALANLAR TEMIZ)"
    logger.info(f"HAKEM MUDAHALESI: HSS Durumu degistirildi -> {durum}")
    return {"mesaj": f"HSS Durumu: {durum}"}
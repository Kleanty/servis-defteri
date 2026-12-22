// Go 1.18+ ornegi (yalnizca standart kutuphane): go run ornek.go
package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"strconv"
	"time"
)

const base = "https://alanadiniz.com/api/v1"
const key = "API_ANAHTARI"

func bildir(kayit map[string]any, deneme int) (int, map[string]any) {
	govde, _ := json.Marshal(kayit)
	istemci := &http.Client{Timeout: 20 * time.Second}
	for n := 0; n < deneme; n++ {
		istek, _ := http.NewRequest("POST", base+"/is-emirleri", bytes.NewReader(govde))
		istek.Header.Set("Authorization", "Bearer "+key)
		istek.Header.Set("Content-Type", "application/json")
		istek.Header.Set("User-Agent", "MuhasebeYazilimi/1.0")
		yanit, err := istemci.Do(istek)
		if err != nil { // ag hatasi: tekrar dene
			time.Sleep(time.Duration(1<<n) * time.Second)
			continue
		}
		ham, _ := io.ReadAll(yanit.Body)
		yanit.Body.Close()
		var j map[string]any
		_ = json.Unmarshal(ham, &j)
		if yanit.StatusCode == 429 { // Retry-After kadar bekle
			bekle, _ := strconv.Atoi(yanit.Header.Get("Retry-After"))
			if bekle == 0 { bekle = 300 }
			time.Sleep(time.Duration(bekle) * time.Second)
			continue
		}
		if yanit.StatusCode >= 500 || (yanit.StatusCode == 409 && j["kod"] == "CONFLICT") { // gecici: ayni kayit_no ile tekrar
			time.Sleep(time.Duration(1<<n) * time.Second)
			continue
		}
		return yanit.StatusCode, j // 200 eslesti/tekrar, 202 incelemeye alindi; 401/422/409 haric (CONFLICT hariç): duzeltmeden tekrar denemeyin
	}
	return 0, map[string]any{"hata": "ulasilamadi"}
}

func main() {
	kod, govde := bildir(map[string]any{
		"kayit_no": "K-10425", "plaka": "35 ABC 123", "km": 120010,
		"yapilan_islem": []string{"Yağ değişimi", "Yağ filtresi"}, "durum": "Tamamlandı",
	}, 3)
	fmt.Println(kod, govde)
}

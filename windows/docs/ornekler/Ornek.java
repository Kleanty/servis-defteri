// Java 11+ ornegi (yalnizca JDK): java Ornek.java
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;

public class Ornek {
    static final String BASE = "https://alanadiniz.com/api/v1";
    static final String KEY = "API_ANAHTARI";

    public static void main(String[] args) throws Exception {
        String json = "{\"kayit_no\":\"K-10425\",\"plaka\":\"35 ABC 123\",\"km\":120010,"
                + "\"yapilan_islem\":[\"Yağ değişimi\",\"Yağ filtresi\"],\"durum\":\"Tamamlandı\"}";
        HttpClient istemci = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(20)).build();
        for (int n = 0; n < 3; n++) {
            HttpRequest istek = HttpRequest.newBuilder(URI.create(BASE + "/is-emirleri"))
                    .timeout(Duration.ofSeconds(20))
                    .header("Authorization", "Bearer " + KEY)
                    .header("Content-Type", "application/json; charset=utf-8")
                    .header("User-Agent", "MuhasebeYazilimi/1.0")           // bos/varsayilan kimlik guvenlik duvarinca engellenebilir
                    .POST(HttpRequest.BodyPublishers.ofString(json)).build();
            try {
                HttpResponse<String> yanit = istemci.send(istek, HttpResponse.BodyHandlers.ofString());
                int kod = yanit.statusCode();
                if (kod == 429) { Thread.sleep(1000L * yanit.headers().firstValue("Retry-After").map(Integer::parseInt).orElse(300)); continue; }
                if (kod >= 500 || (kod == 409 && yanit.body().contains("\"CONFLICT\""))) { Thread.sleep(1000L << n); continue; }   // gecici: ayni kayit_no ile tekrar
                System.out.println(kod + " " + yanit.body());                // 200 eslesti/tekrar, 202 incelemeye alindi
                return;                                                      // 401/422/409 haric (CONFLICT hariç): duzeltmeden tekrar denemeyin
            } catch (java.io.IOException e) { Thread.sleep(1000L << n); }     // ag hatasi: tekrar dene
        }
        System.out.println("ulasilamadi");
    }
}

<?php
// PHP 7.4+ ornegi (ek paket / curl eklentisi gerekmez)
$BASE = "https://alanadiniz.com/api/v1";
$KEY  = "API_ANAHTARI";

function bildir(array $kayit, int $deneme = 3): array {
    global $BASE, $KEY;
    $govde = json_encode($kayit, JSON_UNESCAPED_UNICODE);
    for ($n = 0; $n < $deneme; $n++) {
        $baglam = stream_context_create(['http' => [
            'method' => 'POST', 'timeout' => 20, 'ignore_errors' => true, 'content' => $govde,
            'header' => "Authorization: Bearer $KEY\r\nContent-Type: application/json\r\nUser-Agent: MuhasebeYazilimi/1.0\r\n",
        ]]);
        $yanit = @file_get_contents("$BASE/is-emirleri", false, $baglam);
        if ($yanit === false) { sleep(2 ** $n); continue; }                  // ag hatasi: tekrar dene
        preg_match('#HTTP/\S+ (\d+)#', $http_response_header[0], $m);
        $kod = (int)$m[1];
        $json = json_decode($yanit, true) ?? [];                              // 200 eslesti/tekrar, 202 incelemeye alindi
        if ($kod === 429) {                                                   // cok fazla hatali anahtar denemesi
            $bekle = 300;
            foreach ($http_response_header as $h) if (stripos($h, 'Retry-After:') === 0) $bekle = (int)trim(substr($h, 12));
            sleep($bekle); continue;
        }
        if ($kod >= 500 || ($kod === 409 && ($json['kod'] ?? '') === 'CONFLICT')) { sleep(2 ** $n); continue; }   // gecici: ayni kayit_no ile tekrar
        return [$kod, $json];                                                 // 401/422/409 haric (CONFLICT hariç): duzeltmeden tekrar denemeyin
    }
    return [0, ['hata' => 'ulasilamadi']];
}

[$kod, $govde] = bildir(["kayit_no" => "K-10425", "plaka" => "35 ABC 123", "km" => 120010,
                         "yapilan_islem" => ["Yağ değişimi", "Yağ filtresi"], "durum" => "Tamamlandı"]);
echo $kod, " ", json_encode($govde, JSON_UNESCAPED_UNICODE), "\n";

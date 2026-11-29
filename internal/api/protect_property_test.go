package api

import (
	"encoding/json"
	"math/rand"
	"net/http/httptest"
	"reflect"
	"strings"
	"testing"
	"testing/quick"
)

type rejectedRequest struct {
	Variant        string
	ConfiguredHost string
	Host           string
	CrossSite      bool
	Method         string
	Dest           string
	Path           string
}

func randomDNSName(r *rand.Rand) string {
	labels := make([]string, 2+r.Intn(3))
	for i := range labels {
		b := make([]byte, 1+r.Intn(10))
		for j := range b {
			b[j] = "abcdefghijklmnopqrstuvwxyz0123456789"[r.Intn(36)]
		}
		labels[i] = string(b)
	}
	labels[len(labels)-1] = []string{"test", "example", "invalid", "internal"}[r.Intn(4)]
	return strings.Join(labels, ".")
}

var rejectedHosts = []struct {
	name      string
	crossSite bool
	host      func(configured string, r *rand.Rand) string
}{
	{"same host, cross-site", true, func(c string, _ *rand.Rand) string { return c }},
	{"tunnel port", false, func(c string, _ *rand.Rand) string { return c + ":8080" }},
	{"rebinding name", false, func(c string, _ *rand.Rand) string { return "rebind." + c }},
	{"foreign host", false, func(_ string, r *rand.Rand) string {
		return []string{"localhost:8080", "127.0.0.1:8080", "[::1]:8080", randomDNSName(r)}[r.Intn(4)]
	}},
}

func (rejectedRequest) Generate(r *rand.Rand, _ int) reflect.Value {
	configured := randomDNSName(r)
	req := rejectedRequest{
		ConfiguredHost: configured,
		Method:         []string{"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"}[r.Intn(6)],
		Dest:           []string{"", "document", "empty", "iframe", "script"}[r.Intn(5)],
		Path:           []string{"/", "/reports", "/events?ip=1", "/api/v1/settings", "/api/v1/auth/login"}[r.Intn(5)],
	}
	variant := rejectedHosts[r.Intn(len(rejectedHosts))]
	req.Variant, req.Host, req.CrossSite = variant.name, variant.host(configured, r), variant.crossSite
	if !req.CrossSite {
		req.CrossSite = r.Intn(2) == 0
	}
	return reflect.ValueOf(req)
}

func TestPropertyRejectedRequestsNeverRevealTheConfiguredOrigin(t *testing.T) {
	property := func(req rejectedRequest) bool {
		h := NewHandler(nil, "https://"+req.ConfiguredHost)
		r := httptest.NewRequest(req.Method, "https://"+req.ConfiguredHost+req.Path, nil)
		r.Host = req.Host
		if req.CrossSite {
			r.Header.Set("Sec-Fetch-Site", "cross-site")
		}
		if req.Dest != "" {
			r.Header.Set("Sec-Fetch-Dest", req.Dest)
		}
		w := httptest.NewRecorder()
		h.ServeHTTP(w, r)
		body := w.Body.String()
		if w.Code != 403 || strings.Contains(body, req.ConfiguredHost) {
			t.Logf("status=%d leaked=%v for %+v", w.Code, strings.Contains(body, req.ConfiguredHost), req)
			return false
		}
		html := strings.HasPrefix(w.Header().Get("Content-Type"), "text/html")
		if req.Method == "GET" && req.Dest == "document" {
			ok := html && strings.Contains(body, "관리 화면 주소를 확인하세요") &&
				strings.Contains(w.Header().Get("Content-Security-Policy"), "default-src 'none'") &&
				w.Header().Get("X-Frame-Options") == "DENY"
			if !ok {
				t.Logf("navigation got no guidance page for %+v", req)
			}
			return ok
		}
		var envelope map[string]any
		ok := !html && json.Unmarshal(w.Body.Bytes(), &envelope) == nil && envelope["request_id"] == w.Header().Get("X-Request-ID")
		if !ok {
			t.Logf("API request lost the JSON error envelope for %+v", req)
		}
		return ok
	}
	if err := quick.Check(property, &quick.Config{MaxCount: 500}); err != nil {
		t.Fatal(err)
	}
}

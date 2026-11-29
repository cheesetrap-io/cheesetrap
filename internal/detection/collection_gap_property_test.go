package detection

import (
	"math/rand"
	"reflect"
	"testing"
	"testing/quick"
	"time"

	"cheesetrap/internal/store/db"

	"github.com/jackc/pgx/v5/pgtype"
)

var gapBase = time.Date(2026, 10, 19, 13, 0, 0, 0, time.UTC)

func incident(start, end time.Duration) db.DetectionSensorGapIncidentsRow {
	return db.DetectionSensorGapIncidentsRow{
		StartedAt:       pgtype.Timestamptz{Time: gapBase.Add(start), Valid: true},
		ObservedThrough: pgtype.Timestamptz{Time: gapBase.Add(end), Valid: true},
	}
}

type disjointIncidents struct {
	At        time.Time
	Incidents []db.DetectionSensorGapIncidentsRow
}

func (disjointIncidents) Generate(r *rand.Rand, _ int) reflect.Value {
	at := time.Duration(r.Int63n(int64(48 * time.Hour)))
	var incidents []db.DetectionSensorGapIncidentsRow
	for range r.Intn(6) {
		length := time.Duration(r.Int63n(int64(6 * time.Hour)))
		gap := time.Nanosecond + time.Duration(r.Int63n(int64(24*time.Hour)))
		if r.Intn(2) == 0 {
			incidents = append(incidents, incident(at-gap-length, at-gap))
		} else {
			incidents = append(incidents, incident(at+gap, at+gap+length))
		}
	}
	return reflect.ValueOf(disjointIncidents{gapBase.Add(at), incidents})
}

type coveringIncidents disjointIncidents

func (coveringIncidents) Generate(r *rand.Rand, size int) reflect.Value {
	c := disjointIncidents{}.Generate(r, size).Interface().(disjointIncidents)
	at := c.At.Sub(gapBase)
	before := time.Duration(r.Int63n(int64(6 * time.Hour)))
	after := time.Duration(r.Int63n(int64(6 * time.Hour)))
	switch []string{"at start", "at end", "inside"}[r.Intn(3)] {
	case "at start":
		before = 0
	case "at end":
		after = 0
	}
	c.Incidents = append(c.Incidents, incident(at-before, at+after))
	r.Shuffle(len(c.Incidents), func(i, j int) { c.Incidents[i], c.Incidents[j] = c.Incidents[j], c.Incidents[i] })
	return reflect.ValueOf(coveringIncidents(c))
}

func TestPropertyIncidentsOutsideTheEventNeverFlagIt(t *testing.T) {
	if err := quick.Check(func(c disjointIncidents) bool {
		return !inCollectionGap(c.At, c.Incidents)
	}, &quick.Config{MaxCount: 2000}); err != nil {
		t.Fatal(err)
	}
}

func TestPropertyAnyCoveringIncidentFlagsTheEvent(t *testing.T) {
	if err := quick.Check(func(c coveringIncidents) bool {
		return inCollectionGap(c.At, c.Incidents)
	}, &quick.Config{MaxCount: 2000}); err != nil {
		t.Fatal(err)
	}
}

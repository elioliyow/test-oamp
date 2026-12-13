package model

import "time"

// FaceLink mencatat bahwa wajah seorang peserta sudah terdaftar di kamera RealSense ID F455.
// Data wajah (faceprint) TIDAK disimpan di server: hanya UID, serial kamera, dan waktu.
type FaceLink struct {
	ID           uint      `json:"id" gorm:"primaryKey"`
	UID          string    `json:"uid" gorm:"size:64;not null;uniqueIndex"`
	DeviceSerial string    `json:"device_serial" gorm:"size:64"`
	EnrolledAt   time.Time `json:"enrolled_at"`
	CreatedAt    time.Time `json:"created_at"`
}

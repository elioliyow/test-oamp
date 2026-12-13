package controller

import (
	"net/http"
	"oamp-backend/internal/config"
	"oamp-backend/internal/model"
	"oamp-backend/pkg/response"
	"time"

	"github.com/gin-gonic/gin"
	"gorm.io/gorm/clause"
)

type faceLinkRequest struct {
	UID          string `json:"uid" binding:"required"`
	DeviceSerial string `json:"device_serial"`
}

// POST /api/v1/face-links — catat bahwa wajah peserta sudah didaftarkan di kamera (upsert per UID).
func CreateFaceLink(c *gin.Context) {
	var req faceLinkRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		response.Error(c, http.StatusBadRequest, response.FormatBindError(err))
		return
	}

	var participant model.Participant
	if err := config.DB.Where("uid = ?", req.UID).First(&participant).Error; err != nil {
		response.Error(c, http.StatusNotFound, "Participant not found")
		return
	}

	link := model.FaceLink{
		UID:          req.UID,
		DeviceSerial: req.DeviceSerial,
		EnrolledAt:   time.Now(),
	}

	err := config.DB.Clauses(clause.OnConflict{
		Columns:   []clause.Column{{Name: "uid"}},
		DoUpdates: clause.AssignmentColumns([]string{"device_serial", "enrolled_at"}),
	}).Create(&link).Error
	if err != nil {
		response.Error(c, http.StatusInternalServerError, "Failed to save face link")
		return
	}

	response.CreatedWithMessage(c, "Face link saved", link)
}

// GET /api/v1/face-links — daftar UID yang punya wajah terdaftar (untuk rekonsiliasi dengan kamera).
func GetFaceLinks(c *gin.Context) {
	var links []model.FaceLink
	if err := config.DB.Order("uid ASC").Find(&links).Error; err != nil {
		response.Error(c, http.StatusInternalServerError, "Failed to fetch face links")
		return
	}
	response.OK(c, links)
}

// DELETE /api/v1/face-links/:uid — cabut tautan wajah (mis. persetujuan ditarik).
// Wajah di kamera dihapus terpisah lewat face_service.
func DeleteFaceLink(c *gin.Context) {
	uid := c.Param("uid")
	if err := config.DB.Where("uid = ?", uid).Delete(&model.FaceLink{}).Error; err != nil {
		response.Error(c, http.StatusInternalServerError, "Failed to delete face link")
		return
	}
	response.OKWithMessage(c, "Face link deleted", nil)
}

CREATE DATABASE video_inspection;
USE video_inspection;

-- Table 1: inspected_videos
CREATE TABLE inspected_videos (
    id INT AUTO_INCREMENT PRIMARY KEY,
    video_hash VARCHAR(64) NOT NULL,
    seller_id INT NOT NULL,
    video_bucket_path VARCHAR(512) NULL,
    status ENUM('passed', 'failed', 'manual_passed') NOT NULL,
    inspector_id VARCHAR(50),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Table 2: video_frame_fingerprints
CREATE TABLE video_frame_fingerprints (
    id INT AUTO_INCREMENT PRIMARY KEY,
    video_id INT NOT NULL,
    frame_hash VARCHAR(64) NOT NULL,
    frame_timestamp DECIMAL(10, 2),
    FOREIGN KEY (video_id) REFERENCES inspected_videos(id) ON DELETE CASCADE
);

select * from inspected_videos;
delete from inspected_videos;
drop table inspected_videos;

select * from video_frame_fingerprints;
DELETE FROM video_frame_fingerprints;

TRUNCATE TABLE inspected_videos;
TRUNCATE TABLE video_frame_fingerprints;

SET FOREIGN_KEY_CHECKS = 0;



export const mockPlaylists = [
  {
    id: "pl1",
    name: "Summer Hits 2024",
    tracksCount: 12,
    duration: "42m 15s",
    genre: "Pop / Dance",
    successRate: 91.6, // 11 out of 12 matched
    metadataScore: 94,
    artwork: "https://lh3.googleusercontent.com/aida-public/AB6AXuAjN9X31E7xGEKJHrJU6h3IXAZsHGLPME-XXrTfKTxNyHxZ4qeQrPvZXTwWOm8poQZpEw9XPO9O79KkqVwvBmT8LXGTupk-OqNoJiivPru3Ookr-n1kUFeIC3cqzOcxCIV9Yw1AaTCJXafSkyWVd59LiMM5Xaf_a7mQ7Yk6g01BlB2mP-BbKxBbu-gIQP3Jb9OcVTSNCg48gCEmB5M4-40_7ZHH6qIOfJDiV2v-7a6xGCynepYOPlm4Om08jMs7mwBi9jiWbzCnSqc",
    tracks: [
      { id: "t1_1", title: "Blinding Lights", artist: "The Weeknd", album: "After Hours", duration: "3:20", status: "matched", confidence: 99 },
      { id: "t1_2", title: "Save Your Tears", artist: "The Weeknd", album: "After Hours", duration: "3:35", status: "matched", confidence: 98 },
      { id: "t1_3", title: "Levitating", artist: "Dua Lipa", album: "Future Nostalgia", duration: "3:23", status: "matched", confidence: 99 },
      { id: "t1_4", title: "One Kiss", artist: "Calvin Harris & Dua Lipa", album: "One Kiss", duration: "3:34", status: "matched", confidence: 97 },
      { id: "t1_5", title: "Rare Remix (Live 1994)", artist: "Unknown Artist", album: "Rare Bootlegs", duration: "5:12", status: "failed", confidence: 0, reason: "METADATA MISMATCH",
        alternatives: [
          { id: "alt_1", title: "Rare Remix (Studio Remaster)", artist: "The Curators", album: "Classic Vaults", duration: "5:08", confidence: 88 },
          { id: "alt_2", title: "Rare Remix (Live at Wembley)", artist: "The Curators", album: "Live Eras", duration: "5:20", confidence: 81 },
          { id: "alt_3", title: "Rare Song (Original 1994)", artist: "Originals Band", album: "Epochs", duration: "4:45", confidence: 64 }
        ]
      },
      { id: "t1_6", title: "As It Was", artist: "Harry Styles", album: "Harry's House", duration: "2:47", status: "matched", confidence: 99 },
      { id: "t1_7", title: "Stay", artist: "The Kid LAROI & Justin Bieber", album: "F*CK LOVE 3: OVER YOU", duration: "2:21", status: "matched", confidence: 98 },
      { id: "t1_8", title: "Cold Heart (PNAU Remix)", artist: "Elton John & Dua Lipa", album: "The Lockdown Sessions", duration: "3:22", status: "matched", confidence: 96 },
      { id: "t1_9", title: "Bad Habits", artist: "Ed Sheeran", album: "=", duration: "3:51", status: "matched", confidence: 99 },
      { id: "t1_10", title: "Shivers", artist: "Ed Sheeran", album: "=", duration: "3:27", status: "matched", confidence: 98 },
      { id: "t1_11", title: "Heat Waves", artist: "Glass Animals", album: "Dreamland", duration: "3:58", status: "matched", confidence: 99 },
      { id: "t1_12", title: "About Damn Time", artist: "Lizzo", album: "Special", duration: "3:11", status: "matched", confidence: 97 }
    ]
  },
  {
    id: "pl2",
    name: "Late Night Vibes",
    tracksCount: 8,
    duration: "28m 40s",
    genre: "R&B / Soul",
    successRate: 87.5, // 7 out of 8 matched
    metadataScore: 92,
    artwork: "https://lh3.googleusercontent.com/aida-public/AB6AXuAQYO6xWs6gWmKYlRgp8bC2F3X30drqV-RwY3sLnAsh39YUBfbQ84VNh-Qss76xL-J9i3VQWt1gS4ij_HZUSxJWArxrAxM9v2agzF7qxZQnPYN78fJqvHxvCcQWmA3aubSeQ_KaOnp62O3yLO2A56dL1jYJ5f_0Vmmq52wJFBZiqk5OD8sNO83okeQ6hIlG5vBmNjnr4slLl0Zz-EyNsICQBXjMsg9YEsULrt0WD89Sz-ryrG4gSVffWtLoBEg9YNT3riMgrdplVws",
    tracks: [
      { id: "t2_1", title: "Starboy", artist: "The Weeknd feat. Daft Punk", album: "Starboy", duration: "3:50", status: "matched", confidence: 99 },
      { id: "t2_2", title: "Die For You", artist: "The Weeknd", album: "Starboy", duration: "4:20", status: "matched", confidence: 98 },
      { id: "t2_3", title: "Ocean Eyes (Acoustic)", artist: "Billie Eilish", album: "Don't Smile at Me", duration: "3:20", status: "failed", confidence: 0, reason: "REGIONAL RESTRICTION",
        alternatives: [
          { id: "alt_4", title: "Ocean Eyes", artist: "Billie Eilish", album: "Don't Smile at Me", duration: "3:20", confidence: 99 },
          { id: "alt_5", title: "Ocean Eyes (Remix)", artist: "Billie Eilish & Astronomyy", album: "Ocean Eyes Remixes", duration: "3:56", confidence: 90 },
          { id: "alt_6", title: "Ocean Eyes (Live)", artist: "Billie Eilish", album: "Live at Third Man Records", duration: "3:30", confidence: 82 }
        ]
      },
      { id: "t2_4", title: "Lovely", artist: "Billie Eilish & Khalid", album: "13 Reasons Why S2", duration: "3:20", status: "matched", confidence: 99 },
      { id: "t2_5", title: "Redbone", artist: "Childish Gambino", album: "\"Awaken, My Love!\"", duration: "5:26", status: "matched", confidence: 97 },
      { id: "t2_6", title: "Sweater Weather", artist: "The Neighbourhood", album: "I Love You.", duration: "4:00", status: "matched", confidence: 99 },
      { id: "t2_7", title: "Circles", artist: "Post Malone", album: "Hollywood's Bleeding", duration: "3:35", status: "matched", confidence: 98 },
      { id: "t2_8", title: "Sunflower", artist: "Post Malone & Swae Lee", album: "Spider-Man: Into the Spider-Verse", duration: "2:38", status: "matched", confidence: 99 }
    ]
  },
  {
    id: "pl3",
    name: "Deep Focus Techno",
    tracksCount: 10,
    duration: "58m 10s",
    genre: "Electronic",
    successRate: 90.0, // 9 out of 10 matched
    metadataScore: 89,
    artwork: "https://lh3.googleusercontent.com/aida-public/AB6AXuBnn3jxZXcrnRj90xp20fEWjy4G9Ni2N_gt-5mdlm2cwpJcrAOYysVtQDOHGMbLpaqdC8ovWD8Sl1ehU2lcbwMPNIPPOTXX3E4XyGqBUGUgmtEnZV1l3BASr084eT3z1qnJ8MhobLgNC3AJ9-1YwvSRIbN2yXIaSpG5nW7bhHVvPr1DlCGzdX4PokVjEcBkiE4zhdtReKsST4nAFpU4f_O-waZQvRjWqh2JIivcZeEg3ovS9MHw0vUgVfrASV6c02Ez62-yxh66qUQ",
    tracks: [
      { id: "t3_1", title: "Midnight City", artist: "M83", album: "Hurry Up, We're Dreaming", duration: "4:03", status: "matched", confidence: 99 },
      { id: "t3_2", title: "Intro", artist: "The XX", album: "XX", duration: "2:08", status: "matched", confidence: 99 },
      { id: "t3_3", title: "Intro (Deluxe Edition)", artist: "The XX", album: "XX (Deluxe)", duration: "2:54", status: "failed", confidence: 0, reason: "CONTENT UNAVAILABLE",
        alternatives: [
          { id: "alt_7", title: "Intro", artist: "The XX", album: "XX", duration: "2:08", confidence: 95 },
          { id: "alt_8", title: "Intro (Extended Version)", artist: "The XX", album: "XX Remastered", duration: "4:22", confidence: 85 },
          { id: "alt_9", title: "Intro (Live)", artist: "The XX", album: "Live in London", duration: "3:10", confidence: 78 }
        ]
      },
      { id: "t3_4", title: "Strobe", artist: "deadmau5", album: "For Lack of a Better Name", duration: "10:37", status: "matched", confidence: 98 },
      { id: "t3_5", title: "Adagio for Strings", artist: "Tiësto", album: "Parade of the Athletes", duration: "7:24", status: "matched", confidence: 96 },
      { id: "t3_6", title: "Opus", artist: "Eric Prydz", album: "Opus", duration: "9:03", status: "matched", confidence: 99 },
      { id: "t3_7", title: "Glue", artist: "Bicep", album: "Bicep", duration: "4:29", status: "matched", confidence: 98 },
      { id: "t3_8", title: "Spaceman", artist: "Hardwell", album: "Hardwell Presents Revealed", duration: "6:19", status: "matched", confidence: 97 },
      { id: "t3_9", title: "Animals", artist: "Martin Garrix", album: "Gold Skies EP", duration: "5:04", status: "matched", confidence: 99 },
      { id: "t3_10", title: "Levels", artist: "Avicii", album: "Levels", duration: "3:19", status: "matched", confidence: 99 }
    ]
  },
  {
    id: "pl4",
    name: "Daily Drive Mix",
    tracksCount: 6,
    duration: "21m 12s",
    genre: "Alternative / Indie",
    successRate: 100.0,
    metadataScore: 97,
    artwork: "https://lh3.googleusercontent.com/aida-public/AB6AXuCGW6mrrq8izI0CcyWZ1Va8e7mRoTb5q2XfT4_sew_ciqMTRLaYfVJ1--dsL-4yJwM0HrEYsjJzfjSNxo7AHh_PtRhhsXWAAZx7hgupfENtt1zEtiwA4JdRqcb1wDezwl7bdqlA3y8MGkdfAQtTtR8gBZehZcE_bn9ptaYRBKNRhAJ0iAA6j3KPo4HTcGVRj1pac3mzEd_ilH3UB7Dwbu64_6M5CBrdYCspEBBdOCmJIEovnnfFawj7qZABUl28zZA7m1zxUH92X60",
    tracks: [
      { id: "t4_1", title: "Pumped Up Kicks", artist: "Foster The People", album: "Torches", duration: "3:59", status: "matched", confidence: 99 },
      { id: "t4_2", title: "Riptide", artist: "Vance Joy", album: "Dream Your Life Away", duration: "3:24", status: "matched", confidence: 99 },
      { id: "t4_3", title: "Little Talks", artist: "Of Monsters and Men", album: "My Head Is an Animal", duration: "4:26", status: "matched", confidence: 98 },
      { id: "t4_4", title: "Somebody That I Used to Know", artist: "Gotye feat. Kimbra", album: "Making Mirrors", duration: "4:04", status: "matched", confidence: 99 },
      { id: "t4_5", title: "Safe and Sound", artist: "Capital Cities", album: "In a Tidal Wave of Mystery", duration: "3:13", status: "matched", confidence: 97 },
      { id: "t4_6", title: "Tongue Tied", artist: "Grouplove", album: "Never Trust a Happy Song", duration: "3:38", status: "matched", confidence: 98 }
    ]
  },
  {
    id: "pl5",
    name: "Retro Synthwave",
    tracksCount: 5,
    duration: "24m 15s",
    genre: "Synthwave",
    successRate: 100.0,
    metadataScore: 96,
    artwork: "https://lh3.googleusercontent.com/aida-public/AB6AXuCtO2hFv_77MQ7o1LJMkWW3i8QCb3hVF9hSk8HjqV3Xc2O-TvMxKZZZbow0Kfl6fv8oVda3qcOe4MpRhOxnpZAIlF46xwOH3wqOpQoJmoG5QUi38w5w2OsOZTOCowy9OR-9kho3wFdOr9K9gU92r7Xk_gE9T3ksrNJawh-8E_FN6-X022Bm1e9RjOcWg6T3-e6CHcpZVte0y-oZCmVhsS8PkbZWPjxenvnwE41VysAJOGPm-YIFBIVg105PRMjy9rWDikGBT8pBF6E",
    tracks: [
      { id: "t5_1", title: "Nightcall", artist: "Kavinsky", album: "Outrun", duration: "4:18", status: "matched", confidence: 99 },
      { id: "t5_2", title: "Resonance", artist: "Home", album: "Odyssey", duration: "3:32", status: "matched", confidence: 99 },
      { id: "t5_3", title: "Midnight City", artist: "M83", album: "Hurry Up, We're Dreaming", duration: "4:03", status: "matched", confidence: 99 },
      { id: "t5_4", title: "Tech Noir", artist: "Gunship", album: "Gunship", duration: "4:57", status: "matched", confidence: 98 },
      { id: "t5_5", title: "Fly For Your Life", artist: "Gunship", album: "Gunship", duration: "7:25", status: "matched", confidence: 97 }
    ]
  }
];

export const mockHistory = [
  {
    id: "hist_1",
    playlistId: "pl4",
    playlistName: "Daily Drive Mix",
    playlistArtwork: "https://lh3.googleusercontent.com/aida-public/AB6AXuCGW6mrrq8izI0CcyWZ1Va8e7mRoTb5q2XfT4_sew_ciqMTRLaYfVJ1--dsL-4yJwM0HrEYsjJzfjSNxo7AHh_PtRhhsXWAAZx7hgupfENtt1zEtiwA4JdRqcb1wDezwl7bdqlA3y8MGkdfAQtTtR8gBZehZcE_bn9ptaYRBKNRhAJ0iAA6j3KPo4HTcGVRj1pac3mzEd_ilH3UB7Dwbu64_6M5CBrdYCspEBBdOCmJIEovnnfFawj7qZABUl28zZA7m1zxUH92X60",
    source: "Spotify",
    destination: "YouTube Music",
    totalTracks: 6,
    matchedTracksCount: 6,
    failedTracksCount: 0,
    accuracy: 100,
    duration: "1m 12s",
    date: "2 hours ago",
    status: "Completed",
    tracks: [
      { title: "Pumped Up Kicks", artist: "Foster The People", duration: "3:59", status: "matched" },
      { title: "Riptide", artist: "Vance Joy", duration: "3:24", status: "matched" },
      { title: "Little Talks", artist: "Of Monsters and Men", duration: "4:26", status: "matched" },
      { title: "Somebody That I Used to Know", artist: "Gotye feat. Kimbra", duration: "4:04", status: "matched" },
      { title: "Safe and Sound", artist: "Capital Cities", duration: "3:13", status: "matched" },
      { title: "Tongue Tied", artist: "Grouplove", duration: "3:38", status: "matched" }
    ]
  },
  {
    id: "hist_2",
    playlistId: "pl5",
    playlistName: "Retro Synthwave",
    playlistArtwork: "https://lh3.googleusercontent.com/aida-public/AB6AXuCtO2hFv_77MQ7o1LJMkWW3i8QCb3hVF9hSk8HjqV3Xc2O-TvMxKZZZbow0Kfl6fv8oVda3qcOe4MpRhOxnpZAIlF46xwOH3wqOpQoJmoG5QUi38w5w2OsOZTOCowy9OR-9kho3wFdOr9K9gU92r7Xk_gE9T3ksrNJawh-8E_FN6-X022Bm1e9RjOcWg6T3-e6CHcpZVte0y-oZCmVhsS8PkbZWPjxenvnwE41VysAJOGPm-YIFBIVg105PRMjy9rWDikGBT8pBF6E",
    source: "Spotify",
    destination: "YouTube Music",
    totalTracks: 5,
    matchedTracksCount: 5,
    failedTracksCount: 0,
    accuracy: 100,
    duration: "58s",
    date: "Yesterday",
    status: "Completed",
    tracks: [
      { title: "Nightcall", artist: "Kavinsky", duration: "4:18", status: "matched" },
      { title: "Resonance", artist: "Home", duration: "3:32", status: "matched" },
      { title: "Midnight City", artist: "M83", duration: "4:03", status: "matched" },
      { title: "Tech Noir", artist: "Gunship", duration: "4:57", status: "matched" },
      { title: "Fly For Your Life", artist: "Gunship", duration: "7:25", status: "matched" }
    ]
  }
];

export const mockFaqs = [
  {
    q: "Does it work in both directions?",
    a: "Yes. Move a playlist from Spotify to YouTube Music, or from YouTube Music to Spotify. Switch direction from the dashboard at any time."
  },
  {
    q: "How big can a playlist be?",
    a: "Up to 1,000 songs per transfer. For bigger playlists, split them and run a transfer for each part."
  },
  {
    q: "What happens to songs that aren't on the other service?",
    a: "They're listed in the transfer report as needing review. Search the other service from the report, pick the right version, and it's added to the new playlist."
  },
  {
    q: "How are songs matched?",
    a: "Each song is searched by title and artist, then candidates are scored on how closely the title, artist and length agree. Close matches are added automatically; the rest wait for your review."
  },
  {
    q: "Do you see my password?",
    a: "No. You sign in on Spotify's and Google's own pages, and PlaylistBridge only receives permission to read and create playlists. Disconnect any time from the dashboard."
  }
];

// Sandbox YouTube Music playlists for the YouTube Music → Spotify direction
// Used when YouTube credentials are not configured in .env
export const SANDBOX_YOUTUBE_PLAYLISTS = [
  {
    id: "ytpl_sandbox_1",
    name: "Hindi Classics (Sandbox)",
    tracksCount: 8,
    duration: "34m 20s",
    genre: "Bollywood / Classic",
    successRate: 88.0,
    metadataScore: 91,
    artwork: "https://lh3.googleusercontent.com/aida-public/AB6AXuAjN9X31E7xGEKJHrJU6h3IXAZsHGLPME-XXrTfKTxNyHxZ4qeQrPvZXTwWOm8poQZpEw9XPO9O79KkqVwvBmT8LXGTupk-OqNoJiivPru3Ookr-n1kUFeIC3cqzOcxCIV9Yw1AaTCJXafSkyWVd59LiMM5Xaf_a7mQ7Yk6g01BlB2mP-BbKxBbu-gIQP3Jb9OcVTSNCg48gCEmB5M4-40_7ZHH6qIOfJDiV2v-7a6xGCynepYOPlm4Om08jMs7mwBi9jiWbzCnSqc",
    tracks: [
      { id: "ytt1_1", title: "Jane Woh Kaise Log The", artist: "Hemant Kumar", album: null, duration: "4:15", status: "matched", confidence: 91 },
      { id: "ytt1_2", title: "Lag Ja Gale", artist: "Lata Mangeshkar", album: null, duration: "3:50", status: "matched", confidence: 94 },
      { id: "ytt1_3", title: "Tere Bina Zindagi Se", artist: "Kishore Kumar", album: null, duration: "4:02", status: "matched", confidence: 89 },
      { id: "ytt1_4", title: "Abhi Na Jao Chhod Kar", artist: "Mohammed Rafi & Asha Bhosle", album: null, duration: "4:28", status: "matched", confidence: 87 },
      { id: "ytt1_5", title: "Rut Aa Gayi Re", artist: "Unknown Artist", album: null, duration: "5:10", status: "failed", confidence: 0, reason: "METADATA MISMATCH",
        alternatives: [
          { id: "yalt_1", title: "Rut Aa Gayi Re (Remaster)", artist: "Lata Mangeshkar", album: "Golden Hits", duration: "5:08", confidence: 86 },
          { id: "yalt_2", title: "Rut Aa Gayi Re (Original)", artist: "Hemant Kumar", album: "Classic Collection", duration: "5:12", confidence: 78 }
        ]
      },
      { id: "ytt1_6", title: "Ek Pyar Ka Nagma Hai", artist: "Lata Mangeshkar", album: null, duration: "3:35", status: "matched", confidence: 96 },
      { id: "ytt1_7", title: "Hum Tum Ek Kamre Mein", artist: "Kishore Kumar", album: null, duration: "3:44", status: "matched", confidence: 93 },
      { id: "ytt1_8", title: "Kuch Toh Log Kahenge", artist: "Kishore Kumar", album: null, duration: "4:01", status: "matched", confidence: 90 },
    ]
  },
  {
    id: "ytpl_sandbox_2",
    name: "Lofi Chill Mix (Sandbox)",
    tracksCount: 5,
    duration: "18m 45s",
    genre: "Lofi / Chill",
    successRate: 80.0,
    metadataScore: 88,
    artwork: "https://lh3.googleusercontent.com/aida-public/AB6AXuAQYO6xWs6gWmKYlRgp8bC2F3X30drqV-RwY3sLnAsh39YUBfbQ84VNh-Qss76xL-J9i3VQWt1gS4ij_HZUSxJWArxrAxM9v2agzF7qxZQnPYN78fJqvHxvCcQWmA3aubSeQ_KaOnp62O3yLO2A56dL1jYJ5f_0Vmmq52wJFBZiqk5OD8sNO83okeQ6hIlG5vBmNjnr4slLl0Zz-EyNsICQBXjMsg9YEsULrt0WD89Sz-ryrG4gSVffWtLoBEg9YNT3riMgrdplVws",
    tracks: [
      { id: "ytt2_1", title: "Snowfall", artist: "Øneheart & Reidenshi", album: null, duration: "3:52", status: "matched", confidence: 97 },
      { id: "ytt2_2", title: "She", artist: "Sasha Alex Sloan", album: null, duration: "3:28", status: "matched", confidence: 95 },
      { id: "ytt2_3", title: "Coffee Shop Vibes (Extended Mix - Rare Upload)", artist: "Various Artists", album: null, duration: "4:10", status: "failed", confidence: 0, reason: "METADATA MISMATCH",
        alternatives: [
          { id: "yalt_3", title: "Coffee Shop Vibes", artist: "Lofi Girl", album: "Lofi Hip Hop", duration: "4:08", confidence: 84 }
        ]
      },
      { id: "ytt2_4", title: "Dreaming Of You", artist: "The Coral", album: null, duration: "3:55", status: "matched", confidence: 92 },
      { id: "ytt2_5", title: "Night Owl", artist: "Galimatias", album: null, duration: "3:20", status: "matched", confidence: 90 },
    ]
  }
];


/* Synthetic, frontend-only catalogue and operational records for the Reelhouse demo. */
window.MovieDemoData = {
  cities: ['New Delhi', 'Mumbai', 'Bengaluru', 'Hyderabad', 'Chennai', 'Pune'],
  movies: [
    { id:'monsoon', title:'The Monsoon Letters', tagline:'Some stories find their way home.', genre:'Drama', language:'Hindi', rating:'U/A 13+', score:'8.4', duration:'2h 18m', release:'Now showing', formats:['2D','Dolby Atmos'], tone:'plum', symbol:'✦', synopsis:'A chance discovery in an old railway station sends a young architect on a journey through family memories, a changing city and the letters that were never meant to be found.', cast:['Mira Sen','Aarav Kapoor','Devika Rao'], crew:'Directed by Rhea Malhotra', featured:true },
    { id:'orbit', title:'Orbit: The Last Signal', tagline:'Beyond the silence, someone is listening.', genre:'Sci-Fi', language:'English', rating:'U/A 16+', score:'8.8', duration:'2h 06m', release:'Now showing', formats:['IMAX','3D'], tone:'blue', symbol:'◉', synopsis:'When an uncharted signal reaches a remote research station, a small crew must decide whether answering it will bring humanity closer to the stars—or put everything they know at risk.', cast:['Ishaan Khanna','Leela Thomas','Kabir Dutt'], crew:'Directed by Arjun Menon', featured:true },
    { id:'dhoop', title:'Dhoop Kinare', tagline:'A little sunshine changes everything.', genre:'Comedy', language:'Hindi', rating:'U', score:'7.9', duration:'1h 54m', release:'Now showing', formats:['2D'], tone:'amber', symbol:'☼', synopsis:'A quiet coastal guesthouse, three mismatched travellers and one very determined grandmother turn an ordinary summer into a celebration of second chances.', cast:['Sana Mir','Raghav Bedi','Pooja Nair'], crew:'Directed by Nikhil Varma', featured:true },
    { id:'blackout', title:'The Blackout Hour', tagline:'Every second in the dark has a cost.', genre:'Thriller', language:'Tamil', rating:'A', score:'8.1', duration:'2h 02m', release:'Now showing', formats:['2D','Dolby Atmos'], tone:'red', symbol:'◌', synopsis:'A citywide power failure traps an investigative journalist in a high-rise where every floor hides a different version of the truth.', cast:['Kavin Raj','Anjali Das','Vikram Iyer'], crew:'Directed by Kavya Subramaniam', featured:false },
    { id:'raga', title:'Raga & Rain', tagline:'Two melodies. One unexpected duet.', genre:'Romance', language:'Telugu', rating:'U/A 13+', score:'8.2', duration:'2h 11m', release:'Now showing', formats:['2D'], tone:'rose', symbol:'♫', synopsis:'An indie singer and a classical vocalist clash over a city arts grant, then discover that the best collaborations begin by listening.', cast:['Tara Reddy','Siddharth Rao','Naina Joseph'], crew:'Directed by Anu Varma', featured:false },
    { id:'lastmile', title:'Last Train to Matheran', tagline:'The journey is only just beginning.', genre:'Adventure', language:'English', rating:'U/A 13+', score:'7.7', duration:'1h 48m', release:'Now showing', formats:['2D'], tone:'green', symbol:'↗', synopsis:'Two estranged siblings take the scenic route to honour their father’s final request, and find a new way to move forward together.', cast:['Rehan Patel','Maya Fernandes','Ritu Kulkarni'], crew:'Directed by Samir Joseph', featured:false },
  ],
  upcoming: [
    { title:'Paper Moons', date:'Coming 31 Oct', genre:'Mystery', tone:'blue', symbol:'☾' },
    { title:'The Great Indian Detour', date:'Coming 07 Nov', genre:'Comedy', tone:'amber', symbol:'↗' },
    { title:'Ashes of Tomorrow', date:'Coming 14 Nov', genre:'Action', tone:'red', symbol:'✦' }
  ],
  cinemas: [
    { id:'pvr', name:'PVR Select Citywalk', area:'Saket · 3.2 km', address:'A-3, District Centre, Saket, New Delhi', facilities:['Recliner','Parking','Food court'], screens:8 },
    { id:'inox', name:'INOX Nehru Place', area:'Nehru Place · 6.8 km', address:'Nehru Place Metro Station, New Delhi', facilities:['Dolby Atmos','Wheelchair access','Parking'], screens:6 },
    { id:'cinepolis', name:'Cinépolis Pacific Mall', area:'Tagore Garden · 8.1 km', address:'Pacific Mall, Tagore Garden, New Delhi', facilities:['IMAX','Food court','Parking'], screens:7 }
  ],
  shows: [
    { cinema:'PVR Select Citywalk', area:'Saket', time:'10:30 AM', format:'2D · Hindi', price:220, available:34, screen:'Screen 04' },
    { cinema:'PVR Select Citywalk', area:'Saket', time:'1:45 PM', format:'2D · Hindi', price:260, available:18, screen:'Screen 02' },
    { cinema:'PVR Select Citywalk', area:'Saket', time:'6:20 PM', format:'Dolby Atmos · Hindi', price:390, available:7, screen:'Screen 01' },
    { cinema:'INOX Nehru Place', area:'Nehru Place', time:'11:15 AM', format:'2D · Hindi', price:210, available:42, screen:'Screen 03' },
    { cinema:'INOX Nehru Place', area:'Nehru Place', time:'3:10 PM', format:'2D · Hindi', price:250, available:23, screen:'Screen 05' },
    { cinema:'Cinépolis Pacific Mall', area:'Tagore Garden', time:'7:00 PM', format:'2D · Hindi', price:280, available:12, screen:'Screen 02' },
    { cinema:'Cinépolis Pacific Mall', area:'Tagore Garden', time:'9:30 PM', format:'Dolby Atmos · Hindi', price:420, available:4, screen:'Screen 04' }
  ],
  adminRows: {
    movies: [ ['MV-2041','The Monsoon Letters','Drama · Hindi','Now showing','Published'], ['MV-2042','Orbit: The Last Signal','Sci-Fi · English','Now showing','Published'], ['MV-2043','Dhoop Kinare','Comedy · Hindi','Now showing','Published'], ['MV-2044','The Blackout Hour','Thriller · Tamil','Now showing','Published'], ['MV-2045','Raga & Rain','Romance · Telugu','Now showing','Draft'] ],
    cinemas: [ ['CN-018','PVR Select Citywalk','New Delhi · Saket','8 screens','Active'], ['CN-019','INOX Nehru Place','New Delhi · Nehru Place','6 screens','Active'], ['CN-020','Cinépolis Pacific Mall','New Delhi · Tagore Garden','7 screens','Active'], ['CN-021','PVR Orion Mall','Bengaluru · Rajajinagar','9 screens','Active'] ],
    shows: [ ['SH-8104','The Monsoon Letters','PVR Select Citywalk · S04','Today, 10:30 AM','On sale'], ['SH-8105','Orbit: The Last Signal','INOX Nehru Place · S02','Today, 1:45 PM','On sale'], ['SH-8106','Dhoop Kinare','Cinépolis Pacific Mall · S07','Today, 6:20 PM','On sale'], ['SH-8107','The Blackout Hour','PVR Select Citywalk · S01','Today, 9:30 PM','Suspended'] ],
    pricing: [ ['PR-013','Standard 2D · Weekday','₹180–₹280','All Delhi venues','Active'], ['PR-014','Premium 2D · Weekend','₹260–₹420','Select venues','Active'], ['PR-015','IMAX 3D','₹420–₹650','IMAX screens','Active'], ['PR-016','Recliner add-on','₹180 flat','Participating venues','Review'] ],
    promotions: [ ['CINE20','20% up to ₹200','₹499 minimum','31 Oct 2026','Active'], ['MIDWEEK150','₹150 off','Mon–Thu · 2 tickets','30 Nov 2026','Active'], ['FIRSTSHOW','10% off','First booking','15 Dec 2026','Paused'] ],
    bookings: [ ['RH-8K4P2D','Aarav Sharma','The Monsoon Letters','₹682 · UPI','Confirmed'], ['RH-7M2Q9X','Nisha Rao','Orbit: The Last Signal','₹1,180 · Card','Payment pending'], ['RH-5D3L1A','Rohan Das','Dhoop Kinare','₹520 · Wallet','Cancelled'], ['RH-4J9B6K','Maya Iyer','Raga & Rain','₹746 · UPI','Refund pending'] ],
    payments: [ ['TX-771842','RH-8K4P2D','UPI · ₹682','20 Oct · 7:04 PM','Captured'], ['TX-771843','RH-7M2Q9X','Card · ₹1,180','20 Oct · 7:16 PM','Pending'], ['TX-771844','RH-5D3L1A','Wallet · ₹520','20 Oct · 7:28 PM','Refunded'], ['TX-771845','RH-4J9B6K','UPI · ₹746','20 Oct · 8:02 PM','Refund pending'] ],
    support: [ ['CS-2904','RH-4J9B6K','Refund status','A. Mehta','Open'], ['CS-2903','RH-7M2Q9X','Payment pending','R. Singh','In review'], ['CS-2902','RH-5D3L1A','Show cancellation','P. Nair','Resolved'], ['CS-2901','—','Account recovery','S. Kapoor','Open'] ],
    reports: [ ['Daily sales','Bookings, gross sales, fees, taxes','Today · Delhi','Ready'], ['Payment outcomes','Success, failure, pending, provider','Last 7 days','Ready'], ['Refund backlog','Ageing, amount, provider status','Last 30 days','Ready'], ['Show occupancy','Seats sold / capacity by show','Today · All cities','Processing'] ],
    users: [ ['USR-1001','Aarav Mehta','Cinema Manager','Delhi venues','Active'], ['USR-1002','Nisha Thomas','Content Administrator','All catalogue','Active'], ['USR-1003','Rahul Verma','Operations Administrator','India','Active'], ['USR-1004','Ananya Shah','Finance / Auditor','Reports only','Active'] ],
    audit: [ ['AU-44091','R. Verma','Show suspended','SH-8107','20 Oct · 8:32 PM'], ['AU-44090','N. Thomas','Movie metadata updated','MV-2042','20 Oct · 7:58 PM'], ['AU-44089','A. Mehta','Refund reviewed','RH-4J9B6K','20 Oct · 7:41 PM'], ['AU-44088','R. Verma','Pricing rule changed','PR-014','20 Oct · 6:11 PM'] ],
    settings: [ ['Market','India / INR','Locale and currency','Configured'], ['Booking hold','8 minutes','Client display only in this demo','Prototype'], ['Payment provider','Not connected','Provider, callbacks and reconciliation','Needs setup'], ['Inventory source','Cinema partner API','Per-venue source of truth','Needs setup'] ]
  }
};

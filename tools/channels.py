"""The channel lineup: what airs on every channel, and when.

Edit this file, then rebuild the lineup:   python3 tools/build_lineup.py
Nothing here needs a media library: every channel streams, from free live services,
archive.org or the National Weather Service. (A channel can also play your own videos
from a folder; see folder() below.)

Channel kinds:
  CHANNELS       scheduled channels: pools of programs, and dayparts saying which pool airs when
  IPTV           live streams (HLS links, or Pluto TV channels)
  RADIO          internet radio, shown with a station card
  WEATHER        a WeatherStar-style local forecast (National Weather Service: US only)
  GOLF_WEATHER   golf weather for a city's courses, with hole flyovers

Pool kinds (for CHANNELS):
  archive(collection, ...)   a series on archive.org: one item per episode, in air-date order
  archive_item(id, ...)      a series uploaded as one item holding every episode (or one per season)
  again(pool)                the episode another pool aired last (same-day repeats)
  archive_list(...)          standalone archive.org videos, each its own program
  tapes(*keys)               off-air recordings from TAPES, aired straight through
  folder(path)               every video in a folder of your own (under MEDIA_ROOT)
  rotate(a, b, ...)          alternate between pools, one program each
  daily(a, b, ...)           one pool per day, cycling

Daypart fields: at (HH:MM, the box's local time), pool, hard (start exactly on time),
days (0=Sun..6=Sat). Programs start on the hour or half hour; the gap after one is the
commercial break (or, with ads=None, an "up next" card).
"""


def rotate(*pools):
    return {'kind': 'rotate', 'pools': list(pools)}


def daily(*pools):
    return {'kind': 'daily', 'pools': list(pools)}


def dp(at, pool, hard=False, days=None):
    d = {'at': at, 'pool': pool}
    if hard:
        d['hard'] = True
    if days is not None:
        d['days'] = days
    return d


def archive(collection, show, year, genres, blurb, longest=None, order='sequential'):
    """A series streamed from an archive.org collection (one item per episode, in air-date
    order), never downloaded. longest: leave out episodes over this many minutes (the hour
    specials that wouldn't fit a regular slot)."""
    return {'kind': 'archive', 'collection': collection, 'show': show, 'year': year, 'genres': genres,
            'blurb': blurb, 'longest': longest, 'order': order}


def archive_item(ident, show, year, genres, blurb, longest=None, shortest=5, rating='', order='sequential'):
    """A series uploaded to archive.org as one item holding every episode (ident: its
    identifier, or a list of them, one per season): each video file is an episode, in
    file-name order, titled from its name. longest / shortest (minutes) leave out the specials
    and promos that wouldn't fit a regular slot."""
    return {'kind': 'archive_item', 'items': [ident] if isinstance(ident, str) else list(ident), 'show': show, 'year': year,
            'genres': list(genres), 'blurb': blurb, 'longest': longest, 'shortest': shortest, 'rating': rating, 'order': order}


def again(pool):
    """The episode a pool aired last, again: a network's same-day repeats."""
    return {'kind': 'again', 'pool': pool}


def archive_tapes(*items):
    """Off-air recordings streamed from archive.org, aired straight through in order and
    listed in half-hour parts. items: (identifier, guide title, description)."""
    return {'kind': 'archive_tapes', 'items': [dict(id=i, t=t, s=s) for i, t, s in items]}


def archive_list(*items, genres, order='shuffle'):
    """Videos streamed from archive.org, each its own program. items: (identifier, title,
    year or None, description or '' for archive.org's own)."""
    return {'kind': 'archive_list', 'items': [dict(id=i, t=t, y=y, s=s) for i, t, y, s in items],
            'genres': genres, 'order': order}


def tapes(*keys, fallback=None, ads=None):
    """Recordings from TAPES, in order. fallback: a pool to air if none of them are available;
    ads: a commercial pool of their own (a block's bumps) between them."""
    return {'kind': 'tapes', 'tapes': list(keys), 'fallback': fallback, 'ads': ads}


def folder(path, show=None, genres=('Comedy',), order='sequential'):
    """Every video in a folder under MEDIA_ROOT (sorted by name, subfolders included), as
    episodes of one show (show: its name; default the folder's)."""
    return {'kind': 'folder', 'path': path, 'show': show, 'genres': list(genres), 'order': order}


def movies(*titles, order='shuffle'):
    """Films from the Plex library, as "Title (Year)": a shuffled deck, or a run in order."""
    return {'kind': 'movies', 'titles': list(titles), 'order': order}


def rule(fn, order='shuffle'):
    """Every film in the library where fn(movie) is true (movie: title, year, genres, countries,
    directors, rating...), shuffled."""
    return {'kind': 'rule', 'fn': fn, 'order': order}


def show(title, seasons=None, folder=None, episodes=None):
    """A series from the Plex library, episodes in order. folder: its folder under TV Shows, so
    it's found there even when Plex hasn't scanned it or has matched it to the wrong show.
    episodes: just these (season, episode) pairs, for a channel that only wants a show's
    holiday episodes."""
    return {'kind': 'show', 'show': title, 'seasons': seasons, 'folder': folder, 'episodes': episodes}


def with_ads(pool, ads):
    """The same pool, with its own commercial pool between programs."""
    return {**pool, 'ads': ads}



WEEKDAYS = [1, 2, 3, 4, 5]


# ── scheduled channels ────────────────────────────────────────────────────────
CHANNELS = [
    # Cartoon Network: the off-air tapes (archive.org) around the library's shows. Three
    # of TvChannel's tapes (cn00, cn04, tn01, tn04, hyper) went dark on archive.org.
    dict(num='296', call='CN', name='Cartoon Network', logo='CN.png', ads='cn',
         tagline='Cartoon Cartoons at 3, Toonami at 4, [adult swim] at 11.', pools={
        'cn': tapes('cn98', 'ppg', 'scoob', 'cn02', 'rabbit', 'cn03', fallback='cnlib'),
        'toonami': tapes('tn99', 'dbz244', 'tn02', 'kwb', 'run', fallback='cnlib'),
        'swim': tapes('as02', 'as04', 'as04a', 'as05', 'as05b', 'as07', fallback='swimshows', ads='adultswim'),
        'dragonball': show('Dragon Ball'),
        'naruto': show('Naruto (The Oceans Cut)', seasons=list(range(0, 21)), folder='Naruto (The Ocean Cut)'),
        # Cartoon Cartoons: after school on weekdays, and Cartoon Cartoon Fridays at night
        'powerpuff': show('The Powerpuff Girls'),
        'courage': show('Courage the Cowardly Dog'),
        'scooby': show("What's New, Scooby-Doo?"),
        'toons': rotate('powerpuff', 'courage', 'scooby'),
        'fridays': rotate('powerpuff', 'courage'),
        # Sailor Moon joined Toonami in June 1998, weekdays at 4, as Cloverway's edit (S and SuperS)
        'sailormoon': show('Sailor Moon', seasons=[3, 4]),
        'cnlib': rotate('toons', 'dragonball', 'naruto'),
        'eva': show('Neon Genesis Evangelion'),
        'flcl': show('FLCL'),
        'steins': show('Steins Gate', seasons=[1]),
        'goldenboy': show('Golden Boy'),
        'swimshows': with_ads(rotate('eva', 'flcl', 'steins', 'goldenboy'), 'adultswim'),
    }, dayparts=[
        dp('06:00', 'cn'), dp('09:00', 'dragonball'), dp('12:00', 'cn'),
        dp('15:00', 'toons', days=WEEKDAYS), dp('16:00', 'sailormoon', hard=True, days=WEEKDAYS),
        dp('17:00', 'toonami', hard=True, days=WEEKDAYS), dp('19:00', 'naruto', days=[1, 2, 3, 4]), dp('21:00', 'cn', days=WEEKDAYS),
        dp('19:00', 'fridays', hard=True, days=[5]),
        dp('19:00', 'toonami', hard=True, days=[6]),
        dp('23:00', 'swim', hard=True), dp('02:00', 'swimshows'),
    ]),
    # Nickelodeon: the tapes, with Nick at Nite's commercials after 8 (its own tape went dark)
    dict(num='299', call='NICK', name='Nickelodeon', logo='NICK.png', ads='kids',
         tagline='Nicktoons all day, SNICK on Saturday, Nick at Nite after 8.', pools={
        'nick': tapes('nk00', 'nk01a', 'nk01b', 'nk01c', 'nk01d', 'nk02a', 'nk02b', 'nk03'),
        'snick': tapes('snk98', 'snk02', fallback='nick'),
        'teennick': tapes('teen01', fallback='nick'),
        'nickatnite': with_ads(rotate('nick'), 'nickatnite'),
    }, dayparts=[
        dp('06:00', 'nick'),
        dp('18:00', 'teennick', hard=True, days=[0]), dp('20:00', 'nickatnite', hard=True, days=[0, 1, 2, 3, 4, 5]),
        dp('20:00', 'snick', hard=True, days=[6]), dp('22:00', 'nickatnite', days=[6]),
        dp('02:00', 'nick'),
    ]),
    # PBS Kids: the shows, whole runs, as uploaded to archive.org (one item per series), on
    # the PBS Kids channel's strip (1999-2005; DirecTV gave 295 to Sprout in 2005). No
    # commercials, like PBS: an "up next" card between shows. Sesame Street is an hour, the
    # rest half-hours; shows cut in 10-minute episodes (Bob the Builder, Jay Jay) would leave
    # 20-minute gaps, so they're not here yet.
    dict(num='295', call='PBSKIDS', name='PBS Kids', logo='PBSKIDS.svg', ads=None,
         tagline='Sesame Street at 7, 11 and 7. Mister Rogers after it, Arthur at 3, Teletubbies before bed.', pools={
        'barney': archive_item('barney-friends', 'Barney & Friends', 1992, ['Children', 'Educational'],
                               'Barney, Baby Bop and BJ sing and play with the kids at school.', longest=30, rating='TV-Y'),
        'arthur': archive_item('arthur-1996-complete_202203', 'Arthur', 1996, ['Children', 'Animation'],
                               "Arthur Read, D.W., Buster and Francine, in Elwood City. Marc Brown's books.", longest=30, rating='TV-Y'),
        'rogers': archive_item('mister-rogers-neighborhood-complete-50th-anniversary-tv-series', "Mister Rogers' Neighborhood", 1968,
                               ['Children', 'Educational'], 'Fred Rogers, his neighbors, and the trolley to the Neighborhood of Make-Believe.',
                               longest=30, rating='TV-Y'),
        'sesame': archive_item('sesame-street-2000s', 'Sesame Street', 1969, ['Children', 'Educational'],
                               'Elmo, Big Bird, Oscar and the gang, with the letters and numbers of the day.', longest=60, shortest=40, rating='TV-Y'),
        'teletubbies': archive_item('teletubbies_202012', 'Teletubbies', 1997, ['Children'],
                                    'Tinky Winky, Dipsy, Laa-Laa and Po, over the hills and far away.', longest=30, rating='TV-Y'),
        'dragontales': archive_item('dragon-tales-full-series', 'Dragon Tales', 1999, ['Children', 'Animation'],
                                    'Emmy and Max wish with all their hearts, and go to Dragon Land.', longest=30, rating='TV-Y'),
        'clifford': archive_item('clifford-the-big-red-dog-s-01e-20-clifford-on-parade-follow-the-leader', 'Clifford the Big Red Dog', 2000,
                                 ['Children', 'Animation'], 'Emily Elizabeth and her very big red dog, on Birdwell Island.', longest=30, rating='TV-Y'),
        'caillou': archive_item('caillou-tv-series', 'Caillou', 1997, ['Children', 'Animation'],
                                'A four-year-old, his family and his cat Gilbert.', longest=30, shortest=15, rating='TV-Y'),
        'lions': archive_item('between-the-lions-2000', 'Between the Lions', 2000, ['Children', 'Educational'],
                              'Theo, Cleo, Lionel and Leona run the library, and learn to read.', longest=30, shortest=15, rating='TV-Y'),
        'rainbow': archive_item('ReadingRainbowTVSeries', 'Reading Rainbow', 1983, ['Children', 'Educational'],
                                "LeVar Burton and a book. But you don't have to take his word for it.", longest=30, rating='TV-Y'),
        'zoboo': archive_item(['zoboomafoo-season-1', 'zoboomafoo.-season-2'], 'Zoboomafoo', 1999, ['Children', 'Educational'],
                              'The Kratt brothers and a leaping lemur meet the animals at Animal Junction.', longest=30, rating='TV-Y'),
        'shining': archive_item('shining-time-station_202109', 'Shining Time Station', 1989, ['Children'],
                                'Mr. Conductor tells Thomas the Tank Engine stories at a small-town railway station.', longest=30, rating='TV-Y'),
        'couch': archive_item('the-big-comfy-couch', 'The Big Comfy Couch', 1992, ['Children'],
                              'Loonette the clown and her doll Molly, on a very big couch.', longest=30, rating='TV-Y'),
        'lambchop': archive_item('lamb-chops-play-along', "Lamb Chop's Play-Along", 1992, ['Children'],
                                 'Shari Lewis, Lamb Chop, Charlie Horse and Hush Puppy, and the song that never ends.', longest=30, rating='TV-Y'),
        'bears': archive_item('TheBerenstainBearsFull', 'The Berenstain Bears', 2003, ['Children', 'Animation'],
                              'Brother, Sister, Mama and Papa Bear, down a sunny dirt road deep in Bear Country.', longest=30, rating='TV-Y'),
        'night': rotate('barney', 'rogers', 'teletubbies', 'dragontales', 'clifford', 'caillou', 'lions', 'rainbow', 'zoboo',
                        'shining', 'couch', 'lambchop', 'bears', 'arthur'),
    }, dayparts=[
        dp('06:00', 'barney'), dp('06:30', 'teletubbies'), dp('07:00', 'sesame', hard=True),
        dp('08:00', 'rogers'), dp('08:30', 'caillou'), dp('09:00', 'dragontales'), dp('09:30', 'clifford'),
        dp('10:00', 'barney'), dp('10:30', 'teletubbies'), dp('11:00', 'sesame', hard=True),
        dp('12:00', 'rogers'), dp('12:30', 'lions'), dp('13:00', 'rainbow'), dp('13:30', 'zoboo'),
        dp('14:00', 'shining'), dp('14:30', 'couch'), dp('15:00', 'arthur', hard=True),
        dp('16:00', 'clifford'), dp('16:30', 'dragontales'), dp('17:00', 'arthur'), dp('17:30', 'bears'),
        dp('18:00', 'lambchop'), dp('18:30', 'barney'), dp('19:00', 'sesame', hard=True),
        dp('20:00', 'rogers'), dp('20:30', 'teletubbies'), dp('21:00', 'night'),
    ]),
    dict(num='354', call='G4', name='G4', logo='G4.svg', ads='general',
         tagline='Videogame TV: Attack of the Show! live at 5, X-Play at 6.', pools={
        'aots': archive('attackoftheshow', 'Attack of the Show!', 2005, ['Talk', 'Technology', 'Comedy'],
                        "G4's live nightly look at gadgets, games, the web and pop culture.", longest=60),
        'xplay': archive('g4-xplay', 'X-Play', 2003, ['Technology', 'Comedy'],
                         'Adam Sessler and Morgan Webb review the latest videogames.', longest=30),
        'aots_again': again('aots'),
        'xplay_again': again('xplay'),
        'aots_vault': archive('attackoftheshow', 'Attack of the Show!', 2005, ['Talk', 'Technology', 'Comedy'],
                              "G4's live nightly look at gadgets, games, the web and pop culture.", order='shuffle'),
        'xplay_vault': archive('g4-xplay', 'X-Play', 2003, ['Technology', 'Comedy'],
                               'Adam Sessler and Morgan Webb review the latest videogames.', order='shuffle'),
        'vault': rotate('xplay_vault', 'aots_vault'),
    }, dayparts=[
        # weekdays: last night's episodes in the morning and at lunch
        dp('07:00', 'aots_again', hard=True, days=WEEKDAYS), dp('08:00', 'xplay_again', hard=True, days=WEEKDAYS),
        dp('08:30', 'vault', days=WEEKDAYS),
        dp('11:00', 'aots_again', hard=True, days=WEEKDAYS), dp('12:00', 'xplay_again', hard=True, days=WEEKDAYS),
        dp('12:30', 'vault', days=WEEKDAYS),
        # the new ones, then the night's repeats
        dp('17:00', 'aots', hard=True, days=WEEKDAYS), dp('18:00', 'xplay', hard=True, days=WEEKDAYS),
        dp('18:30', 'vault', days=WEEKDAYS),
        dp('20:00', 'aots_again', hard=True, days=WEEKDAYS), dp('21:00', 'vault', days=WEEKDAYS),
        dp('23:00', 'xplay_again', hard=True, days=WEEKDAYS), dp('23:30', 'vault', days=WEEKDAYS),
        dp('01:30', 'aots_again', hard=True, days=[2, 3, 4, 5, 6]), dp('02:30', 'xplay_again', hard=True, days=[2, 3, 4, 5, 6]),
        dp('03:00', 'vault', days=[2, 3, 4, 5, 6]),
        # weekends: repeats, an AOTS marathon late Saturday, an X-Play marathon late Sunday
        dp('06:00', 'vault', days=[0, 6]),
        dp('21:00', 'aots_vault', hard=True, days=[6]), dp('01:00', 'vault', days=[0]),
        dp('22:00', 'xplay_vault', hard=True, days=[0]), dp('00:30', 'vault', days=[1]),
    ]),
    # The Golf Channel, from archive.org, on 9 next to the golf weather on 8 (DirecTV had it on
    # 605): the network's own shows as
    # taped off the air in 2001-2005 (commercials already cut), with the instruction tapes and
    # golf comedies of the VHS shelf around them. No tournament coverage, and the box adds no
    # commercials; the gaps between programs get the up-next card.
    dict(num='9', call='GOLF', name='The Golf Channel', logo='GOLF.png', ads=None,
         tagline='Golf Channel Academy, lessons from the pros, and the golf video shelf.', pools={
        'gctv': archive_tapes(
            ('mid2001golfchannelshows', 'The Golf Channel Academy',
             'Mid-2001 on The Golf Channel: The Golf Channel Academy and Bobby Jones "Lessons From a Legend."'),
            ('early2003golfchannelshows', 'Golf Channel Academy Live',
             'Early 2003: Golf Channel Academy Live and Playing Lessons From the Pros.'),
            ('2003golfchannelshows', 'Golf Channel Academy Live', 'Golf Channel Academy Live, 2003.'),
            ('early2004golfchannelshows', 'Your Game Night',
             "Early 2004: Your Game Night, Golf Fitness Academy, Champions Tour Learning Center and What's in the Bag."),
            ('2004golfchannelshows', 'Golf Channel Academy Live',
             "Mid-2004: Academy Live, Your Game Night, What's in the Bag and Champions Tour Learning Center."),
            ('2004golfchannelshows2', 'Your Game Night',
             "Late 2004: Your Game Night, Academy Live, Champions Tour Learning Center and What's in the Bag."),
            ('october2004golfchannelshows', 'Golf Channel Academy Live',
             'October 2004: Academy Live, Your Game Night, Champions Tour Learning Center and Bobby Jones "Lessons From a Legend."'),
            ('late2004golfchannelshows', 'Lessons From a Legend',
             'Late 2004: Bobby Jones "Lessons From a Legend," Academy Live and Your Game Night.'),
            ('mid2005golfchannelshows', 'Golf Fitness Academy',
             "Summer 2005: Golf Fitness Academy, Your Game Night, Lessons From the Pros, Champions Tour Learning Center, "
             "What's in the Bag and Golf Central."),
            ('august2005golfchannelshows', 'Your Game Night',
             "August 2005: Your Game Night, Golf Fitness Academy, Academy Live, Playing Lessons From the Pros and What's in the Bag."),
            ('december2005golfchannelshows', 'Grand Slam Champions Clinic',
             'December 2005: the Grand Slam Champions Clinic, Academy Live and Your Game Night.'),
        ),
        'lessons': archive_list(
            ('golfdigest-cureyourslicenow', 'Golf Digest: Cure Your Slice Now', 2000, "Golf Digest's teachers straighten out the slice."),
            ('aj-reveals-the-truth-about-golf-part-3-the-search-for-the-truth-2002',
             'AJ Reveals the Truth About Golf, Part 1', 2002, 'Part one of the swing course: the search for the truth.'),
            ('aj-reveals-the-truth-about-golf-part-3-the-discovery-of-the-truth-2002',
             'AJ Reveals the Truth About Golf, Part 2', 2002, 'Part two: the discovery of the truth.'),
            ('aj-reveals-the-truth-about-golf-part-3-the-application-of-the-truth-2002',
             'AJ Reveals the Truth About Golf, Part 3', 2002, 'Part three: putting the truth to work on the course.'),
            ('aj-reveals-the-truth-about-golf-the-truth-about-the-short-game-2002',
             'AJ Reveals the Truth About the Short Game', 2002, 'Chipping, pitching and putting, the AJ way.'),
            ('golf-my-way', 'Jack Nicklaus: Golf My Way', 1983, "Jack Nicklaus's classic lesson, from the grip to the long game."),
            ('jack-nicklaus-playing-the-game-volume-2-1990-uk-vhs', 'Jack Nicklaus: Playing the Game, Volume 2', 1990,
             'Nicklaus on playing the course, shot by shot.'),
            ('libertymutuals18tipsfrom18legendsofgolf', '18 Tips From 18 Legends of Golf', None,
             "Liberty Mutual's Legends of Golf each share the tip that served them best."),
            ('KissGolf', "Danny McMaster's Kiss Golf", None, 'Keep it simple: a plain-spoken swing lesson.'),
            ('GregNormanGolf', 'Greg Norman Golf', None, 'The Shark teaches his game.'),
            ('vintage-vhs-greg-norman---golf-one-on-one-the-basic-fundamentals', 'Greg Norman: Golf One on One', None,
             'Grip, stance and the basic swing, one on one with Greg Norman.'),
            ('vintage-vhs-arnold-palmer-mastering-the-fundamentals-play-great-golf', 'Arnold Palmer: Mastering the Fundamentals', None,
             "Arnie's fundamentals for playing great golf."),
            ('vintage-vhs-johnny-millers-golf-clinic-fixing-your-swing', "Johnny Miller's Golf Clinic: Fixing Your Swing", None,
             'Johnny Miller diagnoses and fixes the common swing faults.'),
            ('vintage-vhs-golf-digest-8-ways-to-a-better-golf-game', 'Golf Digest: 8 Ways to a Better Golf Game', None,
             "Eight fixes from Golf Digest's teaching panel."),
            ('vintage-vhs-golf-digest-how-to-get-distance--accuracy', 'Golf Digest: How to Get Distance & Accuracy', None,
             'Longer and straighter, from Golf Digest.'),
            ('vintage-vhs-harvey-penicks-little-red-video-lessons-and-teachings-from-a-lifetime-in-golf', "Harvey Penick's Little Red Video",
             None, 'Lessons and teachings from a lifetime in golf.'),
            ('vintage-vhs-harvey-penicks-little-green-video-harvey-penicks-private-golf-lessons', "Harvey Penick's Little Green Video",
             None, "Harvey Penick's private golf lessons."),
            ('vintage-vhs-golfs-most-common-faults-and-cures-with-jim-flick', "Golf's Most Common Faults and Cures", None,
             'Jim Flick on the faults he sees most, and the cures.'),
            ('vintage-vhs-wally-armstrongs-golf-the-easy-way-short-game-drills', "Wally Armstrong's Golf the Easy Way: Short Game Drills",
             None, 'Drills for chipping, pitching and putting.'),
            ('vintage-vhs-feel-your-way-to-better-golf-with-wally-armstrong', 'Feel Your Way to Better Golf', None,
             'Wally Armstrong teaches the swing by feel.'),
            ('vintage-vhs-phil-ritson-video-encyclopedia-of-golf-grip-posture-aim-and-stance', 'Phil Ritson Video Encyclopedia of Golf',
             None, 'Grip, posture, aim and stance.'),
            ('vintage-vhs-golf-for-women', 'Golf for Women', None, 'Instruction for women golfers.'),
            ('vintage-vhs-the-golf-university-short-game', 'The Golf University: Short Game', None, 'A full course on the short game.'),
            ('vintage-vhs-graduate-to-better-golf-with-ken-blanchard--kip-puterbaugh', 'Graduate to Better Golf', None,
             "Ken Blanchard and Kip Puterbaugh's golf school, on tape."),
            ('vintage-vhs-john-darlings-inside-power-path-golf', "John Darling's Inside Power Path", None, 'A swing system for power.'),
            ('vintage-vhs-buddy-sheltons-common-mistakes-by-the-uncommon-golfer', 'Common Mistakes by the (Un)Common Golfer', None,
             "Buddy Shelton on the mistakes everybody makes."),
            ('vintage-vhs-short-game-scoring-secrets-with-the-super-swing-technique', 'Short Game Scoring Secrets', None,
             'Scoring shots with the Super Swing technique.'),
            ('vintage-vhs-super-swing-plus-by-pga-professional-jerry-heard', 'Super Swing Plus', None, "PGA pro Jerry Heard's Super Swing."),
            ('vintage-vhs-gregg-mchattons-distance--maximum-power', "Gregg McHatton's Distance & Maximum Power", None,
             'Long-drive secrets for more distance.'),
            ('vintage-vhs-the-greater-golfer-in-you-volume-2', 'The Greater Golfer in You, Volume 2', None, 'Volume two of the lesson series.'),
            ('a-lesson-with-ledbetter-the-short-game-1991-golf-instructional-vhs', 'A Lesson With Leadbetter: The Short Game', 1991,
             "David Leadbetter's short-game lesson."),
            ('improve-your-golf-master-class-1991-uk-vhs', 'Improve Your Golf: Master Class', 1991, 'A master class from the Improve Your Golf series.'),
            ('improve-your-golf-brush-up-your-basics-1991-uk-vhs', 'Improve Your Golf: Brush Up Your Basics', 1991, 'Back to basics.'),
            ('montys-stroke-savers-1997-uk-vhs', "Monty's Stroke Savers", 1997, "Colin Montgomerie's tips for lower scores."),
            ('15-shots-to-save-your-golf-game-1995-golf-digest-vhs', 'Golf Digest: 15 Shots to Save Your Golf Game', 1995,
             'Fifteen shots every golfer needs.'),
            ('the-longest-drive-impact-solutions', 'The Longest Drive', None, 'Long-drive secrets from Impact Solutions.'),
            genres=['Instructional', 'Golf']),
        'features': archive_list(
            ('leslie-nielsens-bad-golf-my-way-1994-uk-vhs', "Leslie Nielsen's Bad Golf My Way", 1994, 'Leslie Nielsen shows how not to play golf.'),
            ('leslie-nielsens-stupid-little-golf-video-1998-uk-vhs', "Leslie Nielsen's Stupid Little Golf Video", 1998, 'More bad golf, Nielsen-style.'),
            ('vintage-vhs-rodney-dangerfields-guide-to-golf-style--etiquette', "Rodney Dangerfield's Guide to Golf", None,
             'Style and etiquette, Rodney\'s way.'),
            ('golf-gone-crazy', 'Golf Gone Crazy', None, "Golf's oddest moments, trick shots and bloopers."),
            ('mygreatestgolfshot', 'My Greatest Golf Shot', None, "Golf's greats remember the shots they'll never forget."),
            ('dorfs-golf-bible', "Dorf's Golf Bible", 1988, "Tim Conway's Dorf on the rules of golf."),
            ('the-stars-greatest-golf-jokes-1992-uk-vhs', "The Stars' Greatest Golf Jokes", 1992, 'Celebrities tell their favorite golf jokes.'),
            ('vintage-vhs-the-amazing-joey-o-golf-entertainment', 'The Amazing Joey "O"', None, "A trick-shot artist's golf show."),
            ('vintage-vhs-the-wide-world-of-golf-video-magazine-1990-march--april', 'The Wide World of Golf Video Magazine', 1990,
             'The March/April 1990 issue.'),
            ('vintage-vhs-the-wide-world-of-golf-video-magazine-1990-may--june', 'The Wide World of Golf Video Magazine', 1990,
             'The May/June 1990 issue.'),
            ('uncommon-ephemera-vhs-V6', 'Golf in America', None,
             'The Golf Channel looks back at the 1991 Ryder Cup at Kiawah Island (the tape ends early).'),
            ('the-tiger-woods-story_1998', 'The Tiger Woods Story', 1998, "Showtime's 1998 movie about Tiger Woods's rise."),
            genres=['Golf', 'Comedy']),
    }, dayparts=[
        # weekday mornings and middays with the network's own shows; weekend mornings are lessons
        dp('06:00', 'gctv', days=WEEKDAYS), dp('06:00', 'lessons', days=[0, 6]),
        dp('09:00', 'lessons', days=WEEKDAYS),
        dp('12:00', 'gctv', hard=True), dp('15:00', 'lessons'),
        # prime time: Academy Live and Your Game Night, then the comedies and features
        dp('18:00', 'gctv', hard=True), dp('21:00', 'features', hard=True),
        dp('23:00', 'gctv'), dp('02:00', 'lessons'),
    ]),
    # Your own videos, if you have some: put them under MEDIA_ROOT (default ./media) and
    # give them a channel, e.g.
    # dict(num='500', call='MINE', name='My Channel', tagline='Home movies.', ads=None,
    #      pools={'all': folder('Home Movies', show='Home Movies')}, dayparts=[dp('06:00', 'all')]),
]


# Off-air VHS recordings on archive.org, streamed as they play: (identifier, guide title,
# description[, a word every file to air must contain]). Each airs straight through, listed
# in half-hour parts, with the commercials it was taped with. Items do get taken down; the
# build skips any that are gone (six of the originals went dark in October 2026).
TAPES = {
    # Cartoon Network, daytime
    'cn98': ('pink-panther-november-1998', 'Cartoon Network: November 1998', 'The Pink Panther and friends, with the commercials as they aired.'),
    'ppg': ('ppg-vhs', 'The Powerpuff Girls', 'A 1998 Powerpuff Girls taping, ads and all.'),
    'scoob': ('blank-vhs-scoob-witchs-ghost', "Scooby-Doo and the Witch's Ghost", 'The Cartoon Network broadcast, with commercials.', "Witch's Ghost"),
    'cn02': ('CartoonNetworkAndNickelodeonVHS2002', 'Cartoon Network: 2002', 'Afternoon cartoons from 2002.'),
    'cn03': ('cartoon-network-tape-1', 'Cartoon Network: 2003', 'Cartoons and commercials from 2003.'),
    'rabbit': ('vts-01-1_20210131', 'Who Framed Roger Rabbit', 'The Cartoon Network broadcast, mostly complete.', 'VTS_01'),
    # Toonami
    'tn99': ('toonami1999', 'Toonami', 'TOM hosts the afternoon block, 1999.'),
    'tn02': ('ToonamiNovember2002', 'Toonami', 'Toonami from November 2002.'),
    'kwb': ('KWB08162001', "Kids' WB Toonami", 'Thursday, August 16, 2001.'),
    'run': ('ToonamiMidnightRun200120024', 'Toonami Midnight Run', 'The overnight block, 2001-2002.'),
    'dbz244': ('videoplaytv-dragon-ball-z-episode-244', 'Dragon Ball Z', 'Episode 244, as aired on Toonami.'),
    # [adult swim]
    'as02': ('adult-swim-2002_202110', '[adult swim]', 'The block in its first years, 2002.'),
    'as04': ('adult-swim-2004', '[adult swim]', 'A night in 2004, with the commercials as they aired.'),
    'as04a': ('2021-11-10-17-08-35', '[adult swim]', 'Cartoon Network and Adult Swim anime, 2004.'),
    'as05': ('vhs-2005-jan-actn-adult-swim', '[adult swim] Action', 'The Saturday action block, January 2005.'),
    'as05b': ('oct22-2005', '[adult swim]', 'Saturday night, October 22, 2005.'),
    'as07': ('adult-swim-july-2007', '[adult swim]', 'Summer 2007, with commercials.'),
    # Nickelodeon
    'nk00': ('march-11-and-12-2000-nickelodeon', 'Nickelodeon', 'March 11 and 12, 2000, with commercials.'),
    'nk01a': ('2026-01-04-17-43-44-1', 'Nickelodeon', 'August 29, 2001, with commercials.'),
    'nk01b': ('spongebobsync', 'Nicktoons', 'SpongeBob, Invader Zim and more, October 2001.'),
    'nk01c': ('nickelodeon-nicktoons-2001-woc', 'Nicktoons: Wild Hair Day', 'August 25, 2001.'),
    'nk01d': ('2025-08-04-18-57-30-1', 'Nickelodeon', 'Summer 2001 on Nick.'),
    'nk02a': ('nickelodeon-march-1st-2002-woc', 'Nickelodeon', 'Friday, March 1, 2002.'),
    'nk02b': ('nickelodeonsummerbeachhouse2002spongebobpremiere', 'Nickelodeon Summer Beach House', 'Summer 2002, with a SpongeBob premiere.'),
    'nk03': ('nickelodeon-and-cartoon-network-vhs-2003', 'Nickelodeon', 'Nick in 2003.'),
    'snk98': ('snick-january-3-1998', 'SNICK', 'Saturday night, January 3, 1998.'),
    'snk02': ('vts-01-1_20260516_0606', 'SNICK', 'Saturday night, December 14, 2002.'),
    'teen01': ('teen-nick-2001', 'TEENick', 'Sunday night, 2001.'),
}


# Live channels from iptv-org (github.com/iptv-org/iptv), official free ad-supported
# streams only. Locals are on their broadcast numbers, as DirecTV carried them; the rest
# weren't DirecTV channels and sit at the end, from 700. They're live, so the guide shows hour blocks and there's no rewind
# past the moment you tuned in. Streams come and go; re-check with:
#   python3 tools/build_lineup.py --check-iptv
WEEKDAYS = [1, 2, 3, 4, 5]


def news(days, at, mins, title):
    # a newscast in a live channel's weekly guide (days: 0=Sun..6=Sat)
    return dict(days=days, at=at, mins=mins, t=title,
                s='Albuquerque and New Mexico news, weather and sports from KOAT Action 7 News.')


def pluto(channel_id):
    # A Pluto TV channel (free, no account). Its stream link needs a Pluto session, so the
    # server builds it at play time (pluto.js); a fixed link only gets a "not available" slate.
    return f'pluto:{channel_id}'


IPTV = [
    # Broadcast TV, New Mexico first. Only PBS streams its real schedule for free; KOAT
    # streams its newscasts. KOB 4, KRQE 13 and New Mexico PBS aren't streamed freely
    # (an antenna gets all of them). Numbered like locals at the top of the guide.
    dict(num='5', call='PBS', name='PBS', tagline="PBS's national schedule (Pacific feed). New Mexico PBS needs an antenna.",
         url='https://pbs.lls.cdn.pbs.org/pst/index.m3u8'),
    # KOAT's stream carries its live newscasts; between them it runs Hearst's "Very Local".
    # The guide shows the newscasts at their broadcast times (from KOAT's TV listings,
    # Mountain time) and Very Local in the gaps.
    dict(num='7', call='KOAT', name='KOAT Action 7 News', tagline="Albuquerque's ABC station: Action 7 News, and Very Local between newscasts.",
         url='https://aegis-cloudfront-1.tubi.video/2dba5dd9-4097-45e3-b169-56735cc48476/playlist.m3u8',
         guide=dict(tz='America/Denver',
                    filler=dict(t='Very Local', s='Hearst\'s Very Local: travel, food and stories from around the country, between KOAT newscasts.'),
                    slots=[
                        news(WEEKDAYS, '04:30', 30, 'KOAT Action 7 News More in the Morning'),
                        news(WEEKDAYS, '05:00', 120, 'KOAT Action 7 News More in the Morning'),
                        news(WEEKDAYS, '11:00', 60, 'KOAT Action 7 News Live at 11'),
                        news(WEEKDAYS, '16:00', 60, 'KOAT Action 7 News Live at 4'),
                        news(WEEKDAYS + [0], '17:00', 30, 'KOAT Action 7 News Live at 5'),
                        news(WEEKDAYS, '18:00', 30, 'KOAT Action 7 News Live at 6'),
                        news(WEEKDAYS, '22:00', 35, 'KOAT Action 7 News Live at 10'),
                        news([6], '05:00', 240, 'KOAT Action 7 News More in the Morning Saturday'),
                        news([0], '05:00', 240, 'KOAT Action 7 News More in the Morning Sunday'),
                        news([6], '22:00', 30, 'KOAT Action 7 News Live at 10'),
                        news([0], '22:00', 60, 'KOAT Action 7 News Live at 10'),
                    ])),
    dict(num='700', call='MST3K', name='Mystery Science Theater 3000', tagline='Joel, Mike and the bots riff on terrible movies.',
         url='https://d1c73nj8qxp55a.cloudfront.net/Mystery_Science_Theater_3000.m3u8'),
    dict(num='701', call='RIFFTRX', name='RiffTrax', tagline='The MST3K crew, still riffing.',
         url='https://wurlrifftrax.global.transmit.live/hls/68222b9cbe836edbe6f39e74/playlist.m3u8'),
    dict(num='702', call='DRWHO', name='Doctor Who Classic', tagline='The Doctor, 1963 to 1989.',
         url='https://bbc-classicdrwho-1-us.roku.wurl.tv/playlist.m3u8'),
    dict(num='703', call='SNL', name='SNL Vault', tagline='Saturday Night Live sketches from every era.',
         url='https://d4whmvwm0rdvi.cloudfront.net/10007/99993017/hls/master.m3u8?ads.xumo_channelId=99993017'),
    dict(num='704', call='AFV', name="America's Funniest Home Videos", tagline='Camcorders, crotch shots and cats.',
         url='https://linear-12.frequency.stream/dist/plex/12/hls/master/playlist.m3u8'),
    dict(num='705', call='RETRO', name='RetroCrush', tagline='Classic anime from the \'70s, \'80s and \'90s.',
         url='https://linear-899.frequency.stream/dist/cineverse/899/hls/master/playlist.m3u8'),
    dict(num='706', call='PULP', name='Midnight Pulp', tagline='Cult cinema, kung fu and grindhouse.',
         url='https://linear-897.frequency.stream/dist/cineverse/897/hls/master/playlist.m3u8'),
    dict(num='707', call='SHOUT', name='Shout! Factory TV', tagline='Cult TV and movies from the Shout! vault.',
         url='https://d1s1wrpgemt9re.cloudfront.net/Shout_TV.m3u8'),
    dict(num='708', call='ARCHIVE', name='The Archive', tagline='Classic television, all day.',
         url='https://linear-1080.frequency.stream/dist/cineverse/1080/hls/master/playlist.m3u8'),
    dict(num='709', call='ARTS', name='Classic Arts Showcase', tagline='Opera, ballet, jazz and film clips, no commercials.',
         url='https://classicarts.akamaized.net/hls/live/1024257/CAS/master.m3u8'),
    dict(num='710', call='ROADSHW', name='Antiques Roadshow', tagline='PBS appraisals: is it worth a fortune?',
         url='https://amg00953-pbsusa-antiroadshow-xumo-x6ud5.amagi.tv/playlist.m3u8'),
    dict(num='711', call='TRAVEL', name='Tastemade Travel', tagline='Food and places around the world.',
         url='https://d6ef3usc6d9cl.cloudfront.net/Tastemade_Travel.m3u8'),
    dict(num='712', call='SPACE', name='Space Live', tagline='Earth from orbit, live.',
         url='https://linear-1224.frequency.stream/dist/lg-uk/1224/hls/master/playlist.m3u8'),
    dict(num='713', call='NEWS', name='NBC News NOW', tagline='Live news, around the clock.',
         url='https://d1si3n1st4nkgb.cloudfront.net/10502/88896001/hls/master.m3u8?ads.xumo_channelId=88896001'),
    dict(num='714', call='WEATHR', name='WeatherNation', tagline='National and regional weather, live.',
         url='https://d2ferbiwcx1539.cloudfront.net/v1/master/3722c60a815c199d9c0ef36c5b73da68a62b09d1/cc-8zd06wicndthf-ssai-prd/WNNationalSamsung/WNNationalSamsung.m3u8'),
    # WCBS's local news stream, where DirecTV carried WCBS: 380, "CBS East", its distant
    # network feed (the CBS network itself is only on Paramount+)
    dict(num='380', call='WCBS', name='CBS 2 New York', tagline="CBS News New York: WCBS-TV's local news, live.",
         url=pluto('5dc9b8223687ff000936ed79')),
    # Toonami Aftermath: a fan-run Toonami revival (unofficial). The
    # West feed, an hour behind Mountain time, is closer to local than the East feed. It and the
    # anime channels after it aren't DirecTV channels, so they follow the other live ones.
    dict(num='724', call='TOONAMI', name='Toonami Aftermath', tagline='The Toonami block, revived by fans, around the clock.',
         url='http://api.toonamiaftermath.com:3000/pst/playlist.m3u8'),
    dict(num='725', call='POKEMON', name='Pokémon', tagline='Gotta catch \'em all, around the clock.',
         url=pluto('6675c7868768aa0008d7f1c7')),
    dict(num='726', call='YUGIOH', name='Yu-Gi-Oh!', tagline="It's time to duel.",
         url=pluto('5f4ec10ed9636f00089b8c89')),
    dict(num='715', call='COLDCSE', name='Cold Case Files', tagline="A&E's real detectives reopen the unsolved.",
         url=pluto('5c37d6712de254456f7ec340')),
    dict(num='716', call='FORENSC', name='Forensic Files', tagline='No witnesses, just the evidence.',
         url=pluto('5bb1af6a268cae539bcedb0a')),
    dict(num='717', call='HELLSKN', name="Gordon Ramsay's Hell's Kitchen", tagline='Yes, chef.',
         url=pluto('5b4e99f4423e067bd6df6903')),
    dict(num='718', call='DEGRASS', name='Degrassi', tagline='Growing up on Degrassi Street, every era.',
         url=pluto('5c6eeb85c05dfc257e5a50c4')),
    dict(num='719', call='PORTLND', name='Portlandia', tagline='Put a bird on it.',
         url='https://d1uvnirn6lhs2f.cloudfront.net/playlist.m3u8'),
    # cozy cooking, the 2000s kind
    dict(num='720', call='MARTHA', name='The Martha Stewart Channel', tagline='Martha Stewart Living and more. It\'s a good thing.',
         url=pluto('67c62ac2095aea2ec805eb34')),
    dict(num='721', call='GOODEAT', name='Good Eats', tagline="Alton Brown's Good Eats, from Food Network.",
         url=pluto('68bb16ba3efb41cd971f3ce6')),
    dict(num='722', call='ATK', name="America's Test Kitchen", tagline="America's Test Kitchen and Cook's Country.",
         url=pluto('5e84f54a82f05300080e6746')),
    dict(num='723', call='BBCFOOD', name='BBC Food', tagline='British cooking, from the BBC.',
         url='https://d1e9r0b71zfwk7.cloudfront.net/playlist.m3u8'),
]


# Radio, carried like the music channels on DirecTV: audio with a station card. New Mexico
# stations in the 800s; Christmas music at 3, next to the Christmas channel. A station has a
# city (in New Mexico) or a place (where a web stream comes from) for the card.
RADIO = [
    # jazz trios, strings and the crooners' Christmas records, 24 hours, no commercials (checked on air:
    # Nat King Cole, Doris Day, Ferrante & Teicher)
    dict(num='3', call='CAROLS', name='Christmas Lounge', place='stupidpotato.com',
         tagline="Jazz trios, strings and the crooners' Christmas records, around the clock. No commercials.",
         url='https://stupidpotato.com/christmas-lounge/live'),
    dict(num='801', call='KANW', name='KANW 89.1 FM', city='Albuquerque', tagline='Public radio: NPR news and New Mexico music.',
         url='https://playerservices.streamtheworld.com/api/livestream-redirect/KANWFM.mp3'),
    dict(num='802', call='KANW2', name='KANW-2 89.1 HD2', city='Albuquerque', tagline="KANW's second channel.",
         url='https://playerservices.streamtheworld.com/api/livestream-redirect/KANWHD2.mp3'),
    dict(num='803', call='KUNM', name='KUNM 89.9 FM', city='Albuquerque', tagline='Public radio from the University of New Mexico.',
         url='https://playerservices.streamtheworld.com/api/livestream-redirect/KUNMFM_128.mp3'),
    dict(num='804', call='KSFR', name='KSFR 101.1 FM', city='Santa Fe', tagline='Northern New Mexico public radio.',
         url='https://playerservices.streamtheworld.com/api/livestream-redirect/KSFRFM_ICE.aac'),
    dict(num='805', call='KHFM', name='KHFM 95.5 Classical', city='Albuquerque', tagline='Classical music for New Mexico.',
         url='https://live.amperwave.net/direct/agmedia28-khfmfmaac-ibc3'),
    dict(num='806', call='KRWG', name='KRWG 90.7 FM', city='Las Cruces', tagline='Public radio for southern New Mexico.',
         url='https://playerservices.streamtheworld.com/api/livestream-redirect/KRWGFMAAC'),
    dict(num='807', call='KNCE', name='KNCE 93.5 True Taos Radio', city='Taos', tagline='Independent radio from Taos.',
         url='https://shoutcast.brownrice.com:8002/stream'),
]



# ── The Weather Channel ───────────────────────────────────────────────────────
# A WeatherStar-style local forecast loop, live from the National Weather Service,
# with the Trammell Starks music it played under. home: the city the current
# conditions, local and extended forecasts are for. Each city's groups say where
# it shows: 'north' / 'state' observation lists, 'radar' map labels, 'region'
# forecast map (listed in priority order; crowded labels drop out).
def city(name, lat, lon, *groups, station=None):
    # station: an NWS observing station to use instead of the nearest airport, or 'grid'
    # for a village with none nearby: NWS's hourly forecast for right now, at that spot
    return dict(name=name, lat=lat, lon=lon, groups=list(groups), **({'station': station} if station else {}))


WEATHER = dict(
    num='362', call='TWC', name='The Weather Channel', logo='TWC.svg', home='Santa Fe', tz='America/Denver',
    music='sounds/trammell',
    tagline='Local forecasts for northern New Mexico, around the clock.',
    desc='Current conditions, radar, the local and extended forecast and the almanac for Santa Fe and northern '
         'New Mexico, live from the National Weather Service.',
    maps={'radar': [-109.57, 34.6, -102.43, 37.5], 'region': [-113.95, 31.0, -98.05, 37.6]},
    # today's horoscopes, in the crawl along the bottom
    horoscopes=[dict(sign='Leo', dates='Jul 23 - Aug 22'), dict(sign='Aquarius', dates='Jan 20 - Feb 18')],
    cities=[
        city('Santa Fe', 35.687, -105.938, 'north', 'radar'),
        city('Albuquerque', 35.084, -106.651, 'state', 'radar', 'region'),
        city('Taos', 36.407, -105.573, 'north', 'radar', station='F0064'),
        city('El Rito', 36.337, -106.188, 'north', station='grid'),
        city('La Madera', 36.387, -106.043, 'north', station='grid'),
        city('Vallecitos', 36.495, -106.117, 'north', station='grid'),
        city('Española', 35.991, -106.080, 'north', station='G1362'),
        city('Abiquiu', 36.209, -106.320, 'north', station='grid'),
        city('Las Vegas', 35.594, -105.224, 'radar'),
        city('Raton', 36.903, -104.439, 'radar', 'region'),
        city('Farmington', 36.728, -108.219, 'state', 'radar', 'region'),
        city('Gallup', 35.528, -108.743, 'state', 'radar', 'region'),
        city('Tucumcari', 35.172, -103.725, 'state', 'radar', 'region'),
        city('Chama', 36.903, -106.579, 'radar', station='CHMN5'),
        city('Clayton', 36.452, -103.184, 'radar'),
        city('Grants', 35.147, -107.851, 'radar'),
        city('Santa Rosa', 34.938, -104.682, 'radar'),
        city('Roswell', 33.394, -104.523, 'state', 'region'),
        city('Las Cruces', 32.312, -106.778, 'state', 'region'),
        city('Silver City', 32.770, -108.280, 'state', 'region'),
        city('Carlsbad', 32.421, -104.229, 'region'),
        city('Socorro', 34.058, -106.891, 'region'),
        city('Clovis', 34.405, -103.205, 'region'),
        city('Durango', 37.275, -107.880, 'region'),
        city('Alamosa', 37.469, -105.870, 'region'),
        city('Flagstaff', 35.198, -111.651, 'region'),
        city('Amarillo', 35.222, -101.831, 'region'),
        city('Lubbock', 33.578, -101.855, 'region'),
        city('El Paso', 31.762, -106.485, 'region'),
        city('Tucson', 32.222, -110.975, 'region'),
    ],
)


# ── Dirty's Golf Weather: golf weather for the city courses ───────────────────
# Channel 8, beside the Golf Channel on 9, branded for Dirty's Golf Shop. How Albuquerque's municipal golf courses are playing right now, worked
# out from live National Weather Service data, with flyovers of the holes drawn as vectors
# from OpenStreetMap, in the same '90s cable-graphics style as The Weather Channel on 362. Courses: OpenGolfAPI scorecards (opengolf: its course id), OpenStreetMap hole
# lines (osm: the course outline's way id). tools/golf_data.py puts them together.
GOLF_WEATHER = dict(
    num='8', call='DIRTYS', name="Dirty's Golf Weather", logo='DIRTYS.jpg', tz='America/Denver',
    area='Albuquerque City Courses',  # the title card's subtitle
    music='sounds/trammell',
    tagline="How Albuquerque's city golf courses are playing, from live weather.",
    desc='Golf weather for the City of Albuquerque courses: current conditions, how the courses are playing, '
         'tee-time forecasts and hole flyovers, live from the National Weather Service.',
    # the Sunport, for the citywide conditions
    home=dict(name='Albuquerque', lat=35.0402, lon=-106.6094, station='KABQ'),
    courses=[
        dict(key='oso', name='Arroyo del Oso', opengolf='5a302d90-e918-44f0-b546-272d3f92d352', osm=167529001),
        dict(key='ladera', name='Ladera', opengolf='cd5741fd-5d55-4ead-8bbb-71b84f985c90', osm=171463337),
        dict(key='losaltos', name='Los Altos', opengolf='9b47e703-fcd5-4f22-b6f6-8480dc69a9e9', osm=48475012),
        dict(key='puerto', name='Puerto del Sol', opengolf='c91b1f31-0498-4a32-8a25-60af357f1522', osm=164982330),
    ],
)


# ── the Plex library ───────────────────────────────────────────────────────────
# Channels built from the Plex library (tools/plex.py), on their own when the library
# share is mounted; without it the build leaves them out. Each is a 2000s cable network
# (NETWORKS, below) on the number DirecTV gave it; the pools are curated by title.

HALLOWEEN_FRANCHISE = movies(
    'Halloween (1978)', 'Halloween II (1981)', 'Halloween III: Season of the Witch (1982)',
    'Halloween 4: The Return of Michael Myers (1988)', 'Halloween: The Curse of Michael Myers (1995)',
    'Halloween H20: 20 Years Later (1998)', order='sequential')

CHRISTMAS = movies(
    "It's a Wonderful Life (1946)", 'How the Grinch Stole Christmas! - The Ultimate Edition (1966)', 'How the Grinch Stole Christmas (2000)',
    'Home Alone (1990)', 'Home Alone 2: Lost in New York (1992)', 'The Muppet Christmas Carol (1992)',
    'Miracle on 34th Street (1994)', 'Christmas Vacation (1989)', 'Love Actually (2003)', 'Tokyo Godfathers (2003)',
    'The Holdovers (2023)', 'Gremlins (1984)', 'Planes, Trains & Automobiles (1987)', 'Kiss Kiss Bang Bang (2005)', 'Bad Santa (2003)')

ROMANCE = movies(
    'Roman Holiday (1953)', 'Bonjour Tristesse (1958)', 'The Umbrellas of Cherbourg (1964)', "My Night at Maud's (1969)",
    "Claire's Knee (1970)", 'Love in the Afternoon (1972)', 'Pauline at the Beach (1983)', 'A Room with a View (1986)',
    'The Green Ray (1986)', 'Shag (1989)', 'Cinema Paradiso (1988)', 'The Wedding Banquet (1993)', 'True Romance (1993)',
    'Before Sunrise (1995)', 'Haru (1996)', 'In the Mood for Love (2000)', 'Punch-Drunk Love (2002)',
    'Love Actually (2003)', 'Under the Tuscan Sun (2003)', 'Before Sunset (2004)', 'Certified Copy (2010)',
    'A Bigger Splash (2015)', 'The Love Witch (2016)', 'Phantom Thread (2017)', 'Fallen Leaves (2023)', 'Love Streams (1984)')

SUMMER = movies(
    'The Swimmer (1968)', 'La Piscine (1969)', 'Summer Lovers (1982)', 'Pauline at the Beach (1983)',
    'The Green Ray (1986)', 'Shag (1989)', 'Do the Right Thing (1989)', 'Jamon Jamon (1992)', 'Dazed and Confused (1993)',
    'Before Sunrise (1995)', "A Summer's Tale (1996)", 'Stealing Beauty (1996)', 'Y Tu Mamá También (2001)',
    'Bend It Like Beckham (2002)', 'Under the Tuscan Sun (2003)', 'A Bigger Splash (2015)',
    'Everybody Wants Some!! (2016)', 'Mid90s (2018)', 'Fast Times at Ridgemont High (1982)')

SPOOKY_FAMILY = movies(
    'Hocus Pocus (1993)', 'Halloweentown (1998)', 'The Little Vampire (2000)', 'Beetlejuice (1988)', 'Gremlins (1984)',
    'Gremlins 2: The New Batch (1990)', 'Arachnophobia (1990)', 'Little Shop of Horrors (1986)',
    'Edward Scissorhands (1990)', 'The Midnight Hour (1985)', 'Killer Klowns from Outer Space (1988)',
    'The Return of the Living Dead (1985)', 'An American Werewolf in London (1981)', 'Mars Attacks! (1996)',
    'The Others (2001)', 'The Sixth Sense (1999)', 'Cat People (1982)', 'The Company of Wolves (1984)',
    'Army of Darkness (1992)', 'Phantom of the Paradise (1974)')

LYNCH = movies('Blue Velvet (1986)', 'Twin Peaks: Fire Walk with Me (1992)', 'Lost Highway (1997)', 'Mulholland Drive (2001)')

HORROR = rule(lambda m: 'Horror' in m['genres'])

# ── director pools (Director's Chair) ─────────────────────────────────────────

DIRECTORS = {
    'kubrick': ('Stanley Kubrick', None),
    'carpenter': ('John Carpenter', None),
    'lynch': ('David Lynch', None),
    'cronenberg': ('David Cronenberg', None),
    'scorsese': ('Martin Scorsese', None),
    'rohmer': ('Éric Rohmer', None),
    'godard': ('Jean-Luc Godard', None),
    'herzog': ('Werner Herzog', None),
    'kurosawa': ('Akira Kurosawa', None),
    'tarkovsky': ('Andrei Tarkovsky', None),
    'bresson': ('Robert Bresson', None),
    'cassavetes': ('John Cassavetes', None),
    'linklater': ('Richard Linklater', None),
    'pta': ('Paul Thomas Anderson', None),
    'coens': ('Joel Coen', 'Ethan Coen'),
    'malick': ('Terrence Malick', None),
    'raimi': ('Sam Raimi', None),
    'burton': ('Tim Burton', None),
    'argento': ('Dario Argento', None),
    'kiarostami': ('Abbas Kiarostami', None),
    'miike': ('Takashi Miike', None),
    'jackson': ('Peter Jackson', None),
}


def genre(g):
    return rule(lambda m: g in m['genres'])


def years(a, b):
    return rule(lambda m: a <= (m['year'] or 0) <= b)


def made_in(country):
    # primary production country only, so co-productions don't wander in
    return rule(lambda m: m['countries'][:1] == [country])


def by_director(a, b=None):
    return rule(lambda m: a in m['directors'] or (b is not None and b in m['directors']))


# ── the lineup ────────────────────────────────────────────────────────────────

LIBRARY_CHANNELS = [
    # ── basic tier ──
    dict(num='229', call='FAMILY', name='Family Room', tagline='Family favorites, all day.', pools={
        'family': movies(
            'Roman Holiday (1953)', 'Ball of Fire (1941)', 'Star Wars: Episode IV - A New Hope (1977)',
            'Star Wars: Episode V - The Empire Strikes Back (1980)', 'Star Wars: Episode VI - Return of the Jedi (1983)',
            'The NeverEnding Story (1984)', 'The NeverEnding Story II: The Next Chapter (1990)', 'The Princess Bride (1987)',
            'Beetlejuice (1988)', 'Dead Poets Society (1989)', 'Home Alone (1990)', 'Edward Scissorhands (1990)',
            "Don't Tell Mom the Babysitter's Dead (1991)", 'Home Alone 2: Lost in New York (1992)', 'Hocus Pocus (1993)',
            'The Brady Bunch Movie (1995)', 'Halloweentown (1998)', 'The Little Vampire (2000)', 'Spy Kids (2001)',
            'Bend It Like Beckham (2002)', 'Spider-Man (2002)', 'Big Fish (2003)',
            'Pirates of the Caribbean: The Curse of the Black Pearl (2003)', 'Spider-Man 2 (2004)', 'WALL·E (2008)',
            'Belle and Sebastian (2013)', 'Dragon Ball Super: Broly (2018)', 'Little Shop of Horrors (1986)',
            'Star Wars: Episode I - The Phantom Menace (1999)', 'Star Wars: Episode II - Attack of the Clones (2002)'),
    }, dayparts=[dp('06:00', 'family')]),

    dict(num='249', call='COMEDY', name='Comedy Channel', tagline='Sitcoms by day, comedies by night.', pools={
        'louie': show('Louie (2010)'),
        'spaced': show('Spaced'),
        'sitcoms': rotate('spaced', 'louie'),
        'films': movies(
            'Ball of Fire (1941)', 'Roman Holiday (1953)', 'Il Sorpasso (1962)',
            'Dr. Strangelove or: How I Learned to Stop Worrying and Love the Bomb (1964)', 'Airplane! (1980)',
            'Used Cars (1980)', 'Fast Times at Ridgemont High (1982)', 'Repo Man (1984)', 'After Hours (1985)',
            'Tampopo (1985)', 'Planes, Trains & Automobiles (1987)', 'Withnail and I (1987)', 'Beetlejuice (1988)',
            'How to Get Ahead in Advertising (1989)', 'Shag (1989)', 'Arachnophobia (1990)', 'Trust (1990)',
            'Barton Fink (1991)', 'Night on Earth (1991)', 'My Cousin Vinny (1992)', 'Dazed and Confused (1993)',
            'The Wedding Banquet (1993)', 'Eat Drink Man Woman (1994)', 'The Brady Bunch Movie (1995)',
            'Party Girl (1995)', 'Smoke (1995)', 'The Birdcage (1996)', 'Mars Attacks! (1996)',
            'Grosse Pointe Blank (1997)', 'The Big Lebowski (1998)', 'Rush Hour (1998)', 'Go (1999)',
            'O Brother, Where Art Thou? (2000)', 'Little Nicky (2000)', 'Heartbreakers (2001)', 'The Mexican (2001)',
            'Punch-Drunk Love (2002)', 'Bend It Like Beckham (2002)', 'Sideways (2004)', 'The Taste of Tea (2004)',
            'Kiss Kiss Bang Bang (2005)', 'The Devil Wears Prada (2006)', 'Tropic Thunder (2008)',
            'Watching the Detectives (2007)', 'A Pigeon Sat on a Branch Reflecting on Existence (2014)',
            'Tangerine (2015)', 'Everybody Wants Some!! (2016)', 'Mid90s (2018)',
            'The Worst Person in the World (2021)', 'Fallen Leaves (2023)'),
    }, dayparts=[dp('06:00', 'sitcoms'), dp('12:00', 'films'), dp('23:00', 'louie'), dp('01:00', 'films')]),

    dict(num='265', call='DOCS', name='Documentary', tagline='Real life, stranger than fiction.', pools={
        'cosmos': show('Cosmos'),
        'docs': movies(
            'Night and Fog (1956)', 'The House Is Black (1963)', 'Land of Silence and Darkness (1971)', 'F for Fake (1973)',
            'Koyaanisqatsi (1982)', 'Sans Soleil (1983)', 'Willie (1985)', 'The Thin Blue Line (1988)',
            'Lessons of Darkness (1992)', 'Dark Days (2000)', 'Naqoyqatsi (2002)', 'Grizzly Man (2005)',
            'The Act of Killing (2012)', 'The Salt of the Earth (2014)', 'Afternoons of Solitude (2025)',
            'Close-Up (1990)'),
    }, dayparts=[dp('06:00', 'cosmos'), dp('09:00', 'docs'), dp('20:00', 'cosmos'), dp('21:00', 'docs')]),

    dict(num='271', call='PASSPRT', name='Passport', tagline='Food, travel, and Tony Bourdain.', pools={
        'cooks': show("Anthony Bourdain's a Cook's Tour"),
        'noreso': show('No Reservations', seasons=[1, 2, 3, 4, 5]),
        'bourdain': rotate('noreso', 'cooks'),
        'feature': movies(
            'Roman Holiday (1953)', 'Tampopo (1985)', 'The Cook, the Thief, His Wife & Her Lover (1989)',
            'Night on Earth (1991)', 'The Wedding Banquet (1993)', 'Eat Drink Man Woman (1994)', 'Before Sunrise (1995)',
            'Stealing Beauty (1996)', 'Y Tu Mamá También (2001)', 'Under the Tuscan Sun (2003)', 'Sideways (2004)',
            'The Taste of Tea (2004)', 'Certified Copy (2010)'),
    }, dayparts=[dp('06:00', 'cooks'), dp('09:00', 'noreso'), dp('20:00', 'feature', hard=True), dp('22:00', 'bourdain')]),

    dict(num='280', call='SCIFI', name='Orbit', tagline='Science fiction around the clock.', pools={
        'scifi': movies(
            '2001: A Space Odyssey (1968)', 'La Jetée (1962)', 'Solaris (1972)', 'Dark Star (1974)',
            'Star Wars: Episode IV - A New Hope (1977)', 'Stalker (1979)', 'Flash Gordon (1980)',
            'Star Wars: Episode V - The Empire Strikes Back (1980)', 'Escape from New York (1981)', 'Heavy Metal (1981)',
            'The Thing (1982)', 'Time Masters (1982)', 'Videodrome (1983)', 'Star Wars: Episode VI - Return of the Jedi (1983)',
            'Repo Man (1984)', 'Brazil (1985)', 'Aliens (1986)', "Dead Man's Letters (1986)", 'The Fly (1986)',
            'They Live (1988)', 'Killer Klowns from Outer Space (1988)', 'On the Silver Globe (1988)',
            'Terminator 2: Judgment Day (1991)', 'Strange Days (1995)', 'Ghost in the Shell (1995)', 'Mars Attacks! (1996)',
            'Starship Troopers (1997)', 'Star Wars: Episode I - The Phantom Menace (1999)', '28 Days Later (2002)',
            'Star Wars: Episode II - Attack of the Clones (2002)', 'Star Wars: Episode III - Revenge of the Sith (2005)',
            'Children of Men (2006)', 'Paprika (2006)', 'A Scanner Darkly (2006)', 'Melancholia (2011)',
            'Under the Skin (2013)', 'Interstellar (2014)', 'Arrival (2016)',
            'The Substance (2024)', 'Vanilla Sky (2001)'),
    }, dayparts=[dp('06:00', 'scifi')]),

    dict(num='290', call='ANIME', name='Anime Network', tagline='After school, prime time and late night anime.', pools={
        'dragonball': show('Dragon Ball'),
        'naruto': show('Naruto (The Oceans Cut)', seasons=list(range(0, 21)), folder='Naruto (The Ocean Cut)'),
        'eva': show('Neon Genesis Evangelion'),
        'steins': show('Steins Gate', seasons=[1]),
        'flcl': show('FLCL'),
        'goldenboy': show('Golden Boy'),
        'afterschool': rotate('dragonball', 'naruto'),
        'primetime': rotate('eva', 'steins'),
        'latenight': rotate('flcl', 'goldenboy'),
        'films': movies(
            'Grave of the Fireflies (1988)', 'Ghost in the Shell (1995)', 'Perfect Blue (1997)',
            'Neon Genesis Evangelion: Death and Rebirth (1997)', 'Neon Genesis Evangelion: The End of Evangelion (1997)',
            'Tokyo Godfathers (2003)', 'Paprika (2006)', 'Evangelion: 1.0 You Are (Not) Alone (2007)',
            'Evangelion: 2.0 You Can (Not) Advance (2009)', 'Evangelion: 3.0 You Can (Not) Redo (2012)',
            'Dragon Ball Super: Broly (2018)', 'Evangelion: 3.0+1.0 Thrice Upon a Time (2021)'),
    }, dayparts=[dp('06:00', 'dragonball'), dp('15:00', 'afterschool', hard=True), dp('19:00', 'primetime', hard=True),
                 dp('21:00', 'films', hard=True), dp('23:30', 'latenight'), dp('01:00', 'afterschool')]),

    dict(num='296', call='PEAKS', name='The Red Room', tagline='Twin Peaks, all day. David Lynch at night.', pools={
        'peaks': show('Twin Peaks'),
        'lynch': LYNCH,
    }, dayparts=[dp('06:00', 'peaks'), dp('22:00', 'lynch'), dp('00:30', 'peaks')]),

    dict(num='300', call='SEASON', name='Seasons', tagline='Date-night romance, with the holidays as they come.', pools={
        'romance': ROMANCE,
        'spooky': SPOOKY_FAMILY,
        'halloween': HALLOWEEN_FRANCHISE,
        'christmas': CHRISTMAS,
        'summer': SUMMER,
    }, dayparts=[dp('06:00', 'romance')], seasons=[
        dict(name='Spooky Season', **{'from': '09-25', 'to': '10-31'},
             dayparts=[dp('06:00', 'spooky'), dp('20:00', 'halloween'), dp('22:00', 'spooky')]),
        dict(name='Holidays', **{'from': '11-20', 'to': '12-31'}, dayparts=[dp('06:00', 'christmas')]),
        dict(name='Valentine', **{'from': '02-01', 'to': '02-14'}, dayparts=[dp('06:00', 'romance')]),
        dict(name='Summer Vacation', **{'from': '06-01', 'to': '08-31'}, dayparts=[dp('06:00', 'summer')]),
    ]),

    # ── premium movies ──
    dict(num='501', call='PRIME', name='Prime Cinema', tagline='The big ones. A new release every night around 8.', pools={
        'prime': movies(
            'The Godfather Part II (1974)', 'Star Wars: Episode IV - A New Hope (1977)', 'Raging Bull (1980)',
            'The Shining (1980)', 'Amadeus (1984)', 'Aliens (1986)', 'Full Metal Jacket (1987)', 'Batman (1989)',
            'Do the Right Thing (1989)', 'GoodFellas (1990)', 'Terminator 2: Judgment Day (1991)', 'True Romance (1993)',
            'Heat (1995)', 'The Usual Suspects (1995)', 'Trainspotting (1996)', 'The Big Lebowski (1998)',
            'Fear and Loathing in Las Vegas (1998)', 'The Sixth Sense (1999)', 'Gladiator (2000)',
            'Crouching Tiger, Hidden Dragon (2000)', 'O Brother, Where Art Thou? (2000)', "Ocean's Eleven (2001)",
            'Black Hawk Down (2001)', '28 Days Later (2002)', 'City of God (2002)', 'The Pianist (2002)',
            'Spider-Man (2002)', 'Big Fish (2003)', 'Oldboy (2003)', 'Memories of Murder (2003)',
            'Pirates of the Caribbean: The Curse of the Black Pearl (2003)', 'Spider-Man 2 (2004)', 'Children of Men (2006)',
            'The Departed (2006)', 'No Country for Old Men (2007)', 'There Will Be Blood (2007)', 'Drive (2011)',
            'Skyfall (2012)', 'Interstellar (2014)', 'Whiplash (2014)', 'Sicario (2015)', 'Arrival (2016)',
            'Phantom Thread (2017)', 'Hereditary (2018)', '1917 (2019)', 'Once Upon a Time in... Hollywood (2019)',
            'Parasite (2019)', 'The Holdovers (2023)', "Ocean's Twelve (2004)",
            'A Separation (2011)'),
        'premiere': rule(lambda m: (m['year'] or 0) >= 2019),
    }, dayparts=[dp('06:00', 'prime'), dp('20:00', 'premiere'), dp('22:00', 'prime')]),

    dict(num='504', call='VHS', name='Be Kind, Rewind', tagline="The video store shelf, '80s and '90s.", pools={
        'vhs': movies(
            'Airplane! (1980)', 'Used Cars (1980)', 'Flash Gordon (1980)', 'Escape from New York (1981)',
            'Fast Times at Ridgemont High (1982)', 'Gremlins (1984)', 'Repo Man (1984)', 'The NeverEnding Story (1984)',
            'After Hours (1985)', 'Legend (1985)', 'Re-Animator (1985)', 'The Return of the Living Dead (1985)',
            'Aliens (1986)', 'Big Trouble in Little China (1986)', 'The Fly (1986)', 'Evil Dead II (1987)',
            'Hellraiser (1987)', 'The Princess Bride (1987)', 'Planes, Trains & Automobiles (1987)', 'Withnail and I (1987)',
            'Beetlejuice (1988)', 'Bloodsport (1988)', "Child's Play (1988)", 'Killer Klowns from Outer Space (1988)',
            'They Live (1988)', 'Miami Connection (1988)', 'Batman (1989)', 'Shag (1989)', 'Dead Poets Society (1989)',
            'Pump Up the Volume (1990)', 'Home Alone (1990)', 'Arachnophobia (1990)', 'Edward Scissorhands (1990)',
            'Gremlins 2: The New Batch (1990)', "Don't Tell Mom the Babysitter's Dead (1991)",
            'Terminator 2: Judgment Day (1991)', 'Army of Darkness (1992)', 'Basic Instinct (1992)', 'My Cousin Vinny (1992)',
            'Dazed and Confused (1993)', 'Hocus Pocus (1993)', 'True Romance (1993)', 'The Crush (1993)',
            'Natural Born Killers (1994)', 'Hackers (1995)', 'Party Girl (1995)', 'Desperado (1995)',
            'The Brady Bunch Movie (1995)', 'Strange Days (1995)', 'Mars Attacks! (1996)', 'The Birdcage (1996)',
            'The Long Kiss Goodnight (1996)', 'Trainspotting (1996)', 'Grosse Pointe Blank (1997)',
            'Starship Troopers (1997)', 'Rush Hour (1998)', 'Wild Things (1998)', 'Blade (1998)',
            'Enemy of the State (1998)', 'Run Lola Run (1998)', 'Go (1999)', 'Payback (1999)',
            'The Milagro Beanfield War (1988)'),
    }, dayparts=[dp('06:00', 'vhs')]),

    dict(num='506', call='CLASSIC', name='Classic Theater', tagline='Cinema before 1970, uncut.', pools={
        'classic': rule(lambda m: (m['year'] or 9999) < 1970),
    }, dayparts=[dp('06:00', 'classic')]),

    dict(num='507', call='70S', name='Seventies', tagline='New Hollywood and the decade that made it.', pools={
        'seventies': movies(
            'Zabriskie Point (1970)', 'The Doberman Gang (1972)', 'Badlands (1973)', 'The Exorcist (1973)',
            'The Long Goodbye (1973)', 'The Conversation (1974)', 'Dark Star (1974)', 'The Godfather Part II (1974)',
            'Phantom of the Paradise (1974)', 'A Woman Under the Influence (1974)', 'Barry Lyndon (1975)',
            'Dog Day Afternoon (1975)', 'Nashville (1975)', 'Shivers (1975)', 'Three Days of the Condor (1975)',
            'The Killing of a Chinese Bookie (1976)', 'Network (1976)', 'The Omen (1976)', 'Opening Night (1977)',
            'Sorcerer (1977)', 'Star Wars: Episode IV - A New Hope (1977)', 'Suspiria (1977)', 'Days of Heaven (1978)',
            'Halloween (1978)', 'Killer of Sheep (1978)', 'The Amityville Horror (1979)', 'The Brood (1979)',
            'Escape from Alcatraz (1979)', 'The Swimmer (1968)', 'The Holy Mountain (1973)'),
    }, dayparts=[dp('06:00', 'seventies')]),

    dict(num='510', call='ACTION', name='Action Max', tagline='Explosions by day. Street racing after midnight.', pools={
        'action': movies(
            'Lady Snowblood (1973)', 'Escape from New York (1981)', 'Southern Comfort (1981)', 'Police Story (1985)',
            'Aliens (1986)', 'Big Trouble in Little China (1986)', 'Bloodsport (1988)', 'Miami Connection (1988)',
            'Terminator 2: Judgment Day (1991)', 'Hard Boiled (1992)', 'Desperado (1995)', 'Heat (1995)',
            'The Long Kiss Goodnight (1996)', 'Dobermann (1997)', 'Starship Troopers (1997)', 'Blade (1998)',
            'Enemy of the State (1998)', 'Rush Hour (1998)', 'Run Lola Run (1998)', 'Payback (1999)', 'Gladiator (2000)',
            'Crouching Tiger, Hidden Dragon (2000)', 'Black Hawk Down (2001)', 'Resident Evil (2002)', 'Spider-Man (2002)',
            'Ong-Bak (2003)', 'Pirates of the Caribbean: The Curse of the Black Pearl (2003)', 'Spider-Man 2 (2004)',
            'Bronson (2008)', 'Valhalla Rising (2009)', 'Drive (2011)', 'Skyfall (2012)',
            'Monkey Man (2024)', 'The Smashing Machine (2025)', 'The Good, the Bad and the Ugly (1966)',
            'Dead or Alive 2: Birds (2000)'),
        'wangan': movies(
            'Freeway Speedway (1988)', 'Freeway Speedway 2 (1990)', 'Freeway Speedway 3 (1991)',
            'Freeway Speedway 5 (1992)', 'Megalopolis Express Way Trial 4 (1992)',
            'Megalopolis Expressway Trial: Max (1996)', order='sequential'),
    }, dayparts=[dp('06:00', 'action'), dp('00:00', 'wangan'), dp('01:30', 'action')]),

    dict(num='513', call='EPIC', name='Epic Theater', tagline='Three hours and up. Lord of the Rings every Saturday at 9.', pools={
        'epic': movies(
            'Seven Samurai (1954)', 'Lawrence of Arabia (1962)', 'Doctor Zhivago (1965)', 'Andrei Rublev (1966)',
            'The Good, the Bad and the Ugly (1966)', 'La Dolce Vita (1960)', 'Once Upon a Time in the West (1968)',
            'Solaris (1972)', 'The Godfather Part II (1974)', 'Barry Lyndon (1975)', 'Nashville (1975)', 'Stalker (1979)',
            'Amadeus (1984)', 'Ran (1985)', 'Fitzcarraldo (1982)', 'The Last Temptation of Christ (1988)', 'Heat (1995)',
            'Underground (1995)', 'The Thin Red Line (1998)', 'Magnolia (1999)', 'Yi Yi (2000)', 'Gladiator (2000)',
            'The Lord of the Rings: The Fellowship of the Ring (2001)', 'The Lord of the Rings: The Two Towers (2002)',
            'The Lord of the Rings: The Return of the King (2003)', 'There Will Be Blood (2007)',
            'The Assassination of Jesse James by the Coward Robert Ford (2007)', 'Interstellar (2014)', 'Silence (2016)',
            'Once Upon a Time in Anatolia (2011)', 'Drive My Car (2021)'),
        'lotr': movies(
            'The Lord of the Rings: The Fellowship of the Ring (2001)', 'The Lord of the Rings: The Two Towers (2002)',
            'The Lord of the Rings: The Return of the King (2003)', order='sequential'),
    }, dayparts=[dp('06:00', 'epic'), dp('09:00', 'lotr', hard=True, days=[6]), dp('19:30', 'epic', days=[6])]),

    dict(num='516', call='NOIR', name='Noir & Mystery', tagline='Lights low. Everyone is lying.', pools={
        'noir': movies(
            'In a Lonely Place (1950)', 'Sunset Boulevard (1950)', 'Diabolique (1955)', 'Cairo Station (1958)',
            'Pickpocket (1959)', 'Breathless (1960)', 'Purple Noon (1960)', 'High and Low (1963)', 'The Killers (1964)',
            'The Long Goodbye (1973)', 'The Conversation (1974)', 'Three Days of the Condor (1975)',
            'The Ninth Configuration (1980)', 'Body Double (1984)', 'Crimes of Passion (1984)', 'Blue Velvet (1986)',
            'White of the Eye (1987)', 'The Vanishing (1988)', 'Basic Instinct (1992)', 'Twin Peaks: Fire Walk with Me (1992)',
            'The Crush (1993)', 'China Moon (1994)', 'The Usual Suspects (1995)', 'Lost Highway (1997)',
            'Rainy Dog (1997)', 'Wild Things (1998)', 'Ghost Dog: The Way of the Samurai (1999)', 'Sexy Beast (2000)',
            'Mulholland Drive (2001)', 'Memories of Murder (2003)', 'Oldboy (2003)', 'Caché (2005)',
            'Kiss Kiss Bang Bang (2005)', 'The Departed (2006)', 'No Country for Old Men (2007)', 'Drive (2011)',
            'Calvary (2014)', 'Sicario (2015)', 'Heaven Knows What (2015)', 'Good Time (2017)', 'Longlegs (2024)',
            'Vanilla Sky (2001)'),
    }, dayparts=[dp('06:00', 'noir')]),

    dict(num='519', call='AUTEUR', name="Director's Chair", tagline='One director a day, every film we have.', pools={
        **{k: by_director(*v) for k, v in DIRECTORS.items()},
        'director': daily(*DIRECTORS.keys()),
    }, dayparts=[dp('06:00', 'director')]),

    dict(num='527', call='WAR', name='Battlefront', tagline='War and history on the big canvas.', pools={
        'war': movies(
            'Alexander Nevsky (1938)', 'A Man Escaped (1956)', 'Night and Fog (1956)', 'Lawrence of Arabia (1962)',
            'Dr. Strangelove or: How I Learned to Stop Worrying and Love the Bomb (1964)', 'The Battle of Algiers (1966)',
            'The Little Soldier (1970)', 'The Garden of the Finzi-Continis (1970)', 'Aguirre, the Wrath of God (1972)',
            'Barry Lyndon (1975)', 'The Desert of the Tartars (1976)', 'Mephisto (1981)', 'Southern Comfort (1981)',
            'Come and See (1985)', 'Ran (1985)', 'The Mission (1986)', 'Full Metal Jacket (1987)',
            'Grave of the Fireflies (1988)', 'Lessons of Darkness (1992)', 'The Thin Red Line (1998)',
            'Beau Travail (2000)', 'Black Hawk Down (2001)', 'The Pianist (2002)', 'Jarhead (2005)', 'Incendies (2010)',
            'There Be Dragons (2011)', 'Silence (2016)', 'Zama (2017)', '1917 (2019)', 'Hamnet (2025)',
            'The Passion of the Christ (2004)'),
    }, dayparts=[dp('06:00', 'war')]),

    # ── world cinema ──
    dict(num='551', call='PARIS', name='Ciné Paris', tagline='French cinema, from the New Wave on.', pools={
        'paris': movies(
            'Diary of a Country Priest (1951)', 'Diabolique (1955)', 'A Man Escaped (1956)', 'The 400 Blows (1959)',
            'Pickpocket (1959)', 'Breathless (1960)', 'Purple Noon (1960)', 'La Jetée (1962)', 'Sign of the Lion (1962)',
            'Vivre Sa Vie (1962)', 'Band of Outsiders (1964)', 'The Umbrellas of Cherbourg (1964)', 'Pierrot le Fou (1965)',
            'Au Hasard Balthazar (1966)', 'The Collector (1967)', 'La Chinoise (1967)', 'Les Biches (1968)',
            'La Piscine (1969)', "My Night at Maud's (1969)", 'The Milky Way (1969)', 'The Little Soldier (1970)',
            "Claire's Knee (1970)", 'Love in the Afternoon (1972)', 'Tout Va Bien (1972)', 'The Marquise of O (1976)',
            'Perceval (1978)', 'Possession (1981)', 'A Whole Night (1982)', 'Time Masters (1982)', 'A Nos Amours (1983)',
            'Pauline at the Beach (1983)', 'Sans Soleil (1983)', 'Hail Mary (1985)', 'The Green Ray (1986)',
            'La haine (1995)', "A Summer's Tale (1996)", 'Dobermann (1997)', 'Beau Travail (2000)',
            'Trouble Every Day (2001)', 'Caché (2005)', 'Enter the Void (2009)', 'Holy Motors (2012)',
            'Belle and Sebastian (2013)', 'Nouvelle Vague (2025)'),
    }, dayparts=[dp('06:00', 'paris')]),

    dict(num='553', call='EURO', name='Euro Cinema', tagline='Italy, Spain, Germany, the North and beyond.', pools={
        'euro': movies(
            'Black Narcissus (1947)', 'Ordet (1955)', 'Nights of Cabiria (1957)', 'The Seventh Seal (1957)',
            'Wild Strawberries (1957)', 'La Dolce Vita (1960)', "L'avventura (1960)", 'Viridiana (1961)',
            'Il Sorpasso (1962)', '8½ (1963)', 'Red Desert (1964)', 'The Hunt (1966)',
            'The Garden of the Finzi-Continis (1970)', 'Aguirre, the Wrath of God (1972)',
            'Don Juan or If Don Juan Were a Woman (1973)', 'The Spirit of the Beehive (1973)',
            'The Desert of the Tartars (1976)', 'Stroszek (1977)', 'The Marriage of Maria Braun (1979)',
            'Fitzcarraldo (1982)', 'Paris, Texas (1984)', 'Cinema Paradiso (1988)', 'Landscape in the Mist (1988)',
            'The Cook, the Thief, His Wife & Her Lover (1989)', 'Jamon Jamon (1992)', 'Stealing Beauty (1996)',
            'Funny Games (1997)', 'The Idiots (1998)', 'Eternity and a Day (1998)', 'Run Lola Run (1998)',
            'All About My Mother (1999)', 'Ratcatcher (1999)', 'Dogtooth (2009)', 'Melancholia (2011)',
            'A Bigger Splash (2015)', 'Pain and Glory (2019)', 'Parallel Mothers (2021)',
            'The Worst Person in the World (2021)', 'Fallen Leaves (2023)',
            'A Pigeon Sat on a Branch Reflecting on Existence (2014)', 'Afternoons of Solitude (2025)'),
    }, dayparts=[dp('06:00', 'euro')]),

    dict(num='555', call='KINO', name='Kino East', tagline='Soviet and Eastern Bloc cinema.', pools={
        'kino': movies(
            'Alexander Nevsky (1938)', 'I Am Cuba (1964)', 'Andrei Rublev (1966)', 'Daisies (1966)',
            'The Valley of the Bees (1968)', 'Solaris (1972)', 'The Hourglass Sanatorium (1973)', 'Mirror (1975)',
            'Beauty and the Beast (1978)', 'Stalker (1979)', 'Mephisto (1981)', 'Come and See (1985)',
            "Dead Man's Letters (1986)", 'On the Silver Globe (1988)', 'Underground (1995)', 'She-Shaman (1996)'),
    }, dayparts=[dp('06:00', 'kino')]),

    dict(num='557', call='NIPPON', name='Nippon Cinema', tagline='Japanese film, Kurosawa to Hamaguchi.', pools={
        'nippon': movies(
            'A Page of Madness (1926)', 'Ikiru (1952)', 'Seven Samurai (1954)', 'Jigoku (1960)', 'Harakiri (1962)',
            'High and Low (1963)', 'Funeral Parade of Roses (1969)', 'Lady Snowblood (1973)', 'Love Hotel (1985)',
            'Tampopo (1985)', 'Ran (1985)', 'Sweet Home (1989)', 'Haru (1996)', 'Cure (1997)', 'Rainy Dog (1997)',
            'Audition (1999)', 'Dead or Alive (1999)', 'Wild Zero (1999)', 'Dead or Alive 2: Birds (2000)',
            'Nobody Knows (2004)', 'The Taste of Tea (2004)', 'Occult (2009)', 'Bad Film (2012)',
            'Helter Skelter (2012)', 'Like Someone in Love (2012)', 'Videophobia (2020)', 'Drive My Car (2021)'),
    }, dayparts=[dp('06:00', 'nippon')]),

    dict(num='559', call='ASIA', name='Pacific Rim', tagline='Hong Kong, Taiwan, Korea and beyond.', pools={
        'asia': movies(
            'The Boxer\'s Omen (1983)', 'Police Story (1985)', 'Erotic Ghost Story (1990)', 'Hard Boiled (1992)',
            'The Wedding Banquet (1993)', 'Eat Drink Man Woman (1994)', 'Fallen Angels (1995)',
            'Crouching Tiger, Hidden Dragon (2000)', 'In the Mood for Love (2000)', 'Yi Yi (2000)',
            'Millennium Mambo (2001)', 'Oasis (2002)', 'Unknown Pleasures (2002)', 'Memories of Murder (2003)',
            'Oldboy (2003)', 'Ong-Bak (2003)', 'Parasite (2019)', 'Rush Hour (1998)'),
    }, dayparts=[dp('06:00', 'asia')]),

    dict(num='561', call='LATINO', name='Cine Latino', tagline='Buñuel, Jodorowsky and Latin American cinema.', pools={
        'latino': movies(
            'Nazarin (1959)', 'Viridiana (1961)', 'The Milky Way (1969)', 'Antonio das Mortes (1969)', 'El Topo (1970)',
            'The Holy Mountain (1973)', 'Alucarda (1977)', 'Asparagus (1979)', 'Under the Volcano (1984)',
            'Poison for the Fairies (1986)', 'Santa Sangre (1989)', 'Amores Perros (2000)', "The Devil's Backbone (2001)",
            'Y Tu Mamá También (2001)', 'City of God (2002)', 'The Crime of Padre Amaro (2002)', 'Babel (2006)',
            'Jauja (2014)', 'Embrace of the Serpent (2015)', 'Zama (2017)'),
    }, dayparts=[dp('06:00', 'latino')]),

    dict(num='563', call='SLOW', name='The Long Take', tagline='Slow cinema. Satantango, Sundays at 1.', pools={
        'slow': movies(
            'Ordet (1955)', 'Diary of a Country Priest (1951)', 'Au Hasard Balthazar (1966)', "L'avventura (1960)",
            'Red Desert (1964)', 'Andrei Rublev (1966)', 'The Valley of the Bees (1968)', 'Solaris (1972)',
            'The Spirit of the Beehive (1973)', 'Mirror (1975)', 'Days of Heaven (1978)', 'Killer of Sheep (1978)',
            'Stalker (1979)', 'A Whole Night (1982)', 'Koyaanisqatsi (1982)', 'Landscape in the Mist (1988)',
            'Close-Up (1990)', 'Taste of Cherry (1997)', 'Eternity and a Day (1998)', 'Yi Yi (2000)',
            'Millennium Mambo (2001)', 'Unknown Pleasures (2002)', 'Wendy and Lucy (2008)', 'Certified Copy (2010)',
            "Meek's Cutoff (2010)", 'Once Upon a Time in Anatolia (2011)', 'The Tree of Life (2011)',
            'Like Someone in Love (2012)', 'Jauja (2014)', 'A Pigeon Sat on a Branch Reflecting on Existence (2014)',
            'Zama (2017)', 'Drive My Car (2021)', "This Is Not a Burial, It's a Resurrection (2021)",
            'Fallen Leaves (2023)', 'Afternoons of Solitude (2025)'),
        'satantango': movies('Satantango (1994)'),
    }, dayparts=[dp('06:00', 'slow'), dp('13:00', 'satantango', hard=True, days=[0]), dp('20:30', 'slow', hard=True, days=[0])]),

    dict(num='565', call='MIDNITE', name='Midnight Movies', tagline='Cult, surreal and strange. Always after dark here.', pools={
        'midnight': movies(
            'Daisies (1966)', 'Funeral Parade of Roses (1969)', 'El Topo (1970)', 'The Holy Mountain (1973)',
            'The Hourglass Sanatorium (1973)', 'Phantom of the Paradise (1974)', 'The Visitor (1979)',
            'Heavy Metal (1981)', 'Possession (1981)', 'Time Masters (1982)', 'The Boxer\'s Omen (1983)',
            'Videodrome (1983)', 'Repo Man (1984)', 'Crimes of Passion (1984)', 'Brazil (1985)',
            'The Cook, the Thief, His Wife & Her Lover (1989)', 'Santa Sangre (1989)', 'Erotic Ghost Story (1990)',
            'Natural Born Killers (1994)', 'Body Melt (1994)', 'Gummo (1997)', 'Fear and Loathing in Las Vegas (1998)',
            'Wild Zero (1999)', 'Enter the Void (2009)', 'Dogtooth (2009)', 'Bad Film (2012)', 'Holy Motors (2012)',
            'Helter Skelter (2012)', 'Under the Skin (2013)', 'The Love Witch (2016)', 'Videophobia (2020)', 'Aria (1987)'),
    }, dayparts=[dp('06:00', 'midnight')]),

    dict(num='567', call='INDIE', name='Indie Film', tagline='American independents, Cassavetes to the Safdies.', pools={
        'indie': movies(
            'Killer of Sheep (1978)', 'Love Streams (1984)', 'Sweetie (1989)', 'Trust (1990)', 'Night on Earth (1991)',
            'My Own Private Idaho (1991)', 'Bad Lieutenant (1992)', 'Household Saints (1993)', 'Before Sunrise (1995)',
            'Party Girl (1995)', 'Safe (1995)', 'Smoke (1995)', 'Gummo (1997)', 'Ghost Dog: The Way of the Samurai (1999)',
            'Dark Days (2000)', 'May (2002)', 'Punch-Drunk Love (2002)', 'Before Sunset (2004)', 'Mysterious Skin (2004)',
            'Sideways (2004)', 'A Scanner Darkly (2006)', 'Watching the Detectives (2007)', 'Wendy and Lucy (2008)',
            'Synecdoche, New York (2008)', "Meek's Cutoff (2010)", 'Inside Llewyn Davis (2013)', 'Whiplash (2014)',
            'Tangerine (2015)', 'Heaven Knows What (2015)', "Henry Gamble's Birthday Party (2015)",
            'The Love Witch (2016)', 'Good Time (2017)', 'Mid90s (2018)', 'The Rider (2018)', 'Fool for Love (1985)',
            'The Adjuster (1991)'),
    }, dayparts=[dp('06:00', 'indie')]),

    # ── added in the second wave: decades, places, moods and franchises ──
    dict(num='231', call='TEEN', name='Teen Scene', tagline='Growing up, acting out, staying out late.', pools={
        'teen': movies(
            'The 400 Blows (1959)', 'Prom Night (1980)', 'Fast Times at Ridgemont High (1982)', 'The NeverEnding Story (1984)',
            'Dead Poets Society (1989)', 'Shag (1989)', 'Pump Up the Volume (1990)', 'Edward Scissorhands (1990)',
            "Don't Tell Mom the Babysitter's Dead (1991)", 'Dazed and Confused (1993)', 'The Crush (1993)', 'Hocus Pocus (1993)',
            'La haine (1995)', 'Hackers (1995)', 'Gummo (1997)', 'Wild Things (1998)', 'Halloweentown (1998)', 'Ratcatcher (1999)',
            'Y Tu Mamá También (2001)', 'Spy Kids (2001)', 'Bend It Like Beckham (2002)', 'Mysterious Skin (2004)',
            'Everybody Wants Some!! (2016)', 'Mid90s (2018)'),
    }, dayparts=[dp('06:00', 'teen')]),

    dict(num='233', call='COZY', name='Comfort Food', tagline='Feel-good films for a blanket and a bowl of noodles.', pools={
        'cozy': movies(
            'Ball of Fire (1941)', 'Roman Holiday (1953)', 'Tampopo (1985)', 'A Room with a View (1986)', 'The Green Ray (1986)',
            'The Princess Bride (1987)', 'Planes, Trains & Automobiles (1987)', 'Cinema Paradiso (1988)', 'Shag (1989)',
            'Night on Earth (1991)', 'The Wedding Banquet (1993)', 'Eat Drink Man Woman (1994)', 'Before Sunrise (1995)',
            'Smoke (1995)', 'The Birdcage (1996)', "A Summer's Tale (1996)", 'O Brother, Where Art Thou? (2000)',
            'Bend It Like Beckham (2002)', 'Big Fish (2003)', 'Under the Tuscan Sun (2003)', 'Sideways (2004)',
            'The Taste of Tea (2004)', 'WALL·E (2008)', 'Belle and Sebastian (2013)', 'Fallen Leaves (2023)', 'The Holdovers (2023)'),
    }, dayparts=[dp('06:00', 'cozy')]),

    # Lifetime bought Desperate Housewives' cable reruns, premiering them Saturdays at 11 Eastern in 2006
    # (9 here); two a night, Monday to Saturday
    dict(num='235', call='LOVE', name='Love Stories', tagline='Romance, all day. Desperate Housewives at 9.', pools={
        'love': genre('Romance'),
        'dh': show('Desperate Housewives'),
    }, dayparts=[dp('06:00', 'love'), dp('21:00', 'dh', hard=True, days=[1, 2, 3, 4, 5, 6]), dp('23:00', 'love')]),

    dict(num='237', call='ROAD', name='Open Road', tagline='Road movies and long drives.', pools={
        'road': movies(
            'Il Sorpasso (1962)', 'Pierrot le Fou (1965)', 'The Swimmer (1968)', 'Zabriskie Point (1970)', 'Badlands (1973)',
            'Sorcerer (1977)', 'Stroszek (1977)', 'Used Cars (1980)', 'Paris, Texas (1984)', 'Repo Man (1984)',
            'Planes, Trains & Automobiles (1987)', 'Landscape in the Mist (1988)', 'Freeway Speedway (1988)',
            'My Own Private Idaho (1991)', 'Night on Earth (1991)', 'Natural Born Killers (1994)', 'Taste of Cherry (1997)',
            'Fear and Loathing in Las Vegas (1998)', 'Y Tu Mamá También (2001)', 'Sideways (2004)', 'Wendy and Lucy (2008)',
            "Meek's Cutoff (2010)", 'Embrace of the Serpent (2015)', 'The Rider (2018)'),
    }, dayparts=[dp('06:00', 'road')]),

    dict(num='239', call='NYC', name='New York, New York', tagline='Five boroughs, 24 hours.', pools={
        'nyc': movies(
            'The Hustler (1961)', 'Dog Day Afternoon (1975)', 'Network (1976)', 'Opening Night (1977)',
            'Escape from New York (1981)', 'After Hours (1985)', 'Do the Right Thing (1989)', 'Gremlins 2: The New Batch (1990)',
            'Bad Lieutenant (1992)', 'Home Alone 2: Lost in New York (1992)', 'Household Saints (1993)', 'Party Girl (1995)',
            'Smoke (1995)', 'Hackers (1995)', 'Ghost Dog: The Way of the Samurai (1999)', 'Dark Days (2000)',
            'Spider-Man (2002)', 'Spider-Man 2 (2004)', 'The Devil Wears Prada (2006)', 'Synecdoche, New York (2008)',
            'Inside Llewyn Davis (2013)', 'Heaven Knows What (2015)', 'Good Time (2017)'),
    }, dayparts=[dp('06:00', 'nyc')]),

    dict(num='241', call='LA', name='Hollywood & Vine', tagline='Los Angeles on film, sunshine and noir.', pools={
        'la': movies(
            'In a Lonely Place (1950)', 'Sunset Boulevard (1950)', 'The Long Goodbye (1973)',
            'The Killing of a Chinese Bookie (1976)', 'Killer of Sheep (1978)', 'Body Double (1984)', 'Love Streams (1984)',
            'Repo Man (1984)', 'Barton Fink (1991)', 'Terminator 2: Judgment Day (1991)', 'Heat (1995)', 'Strange Days (1995)',
            'Lost Highway (1997)', 'The Big Lebowski (1998)', 'Go (1999)', 'Magnolia (1999)', 'Mulholland Drive (2001)',
            'Punch-Drunk Love (2002)', 'Kiss Kiss Bang Bang (2005)', 'Drive (2011)', 'Tangerine (2015)', 'Mid90s (2018)',
            'Once Upon a Time in... Hollywood (2019)'),
    }, dayparts=[dp('06:00', 'la')]),

    dict(num='252', call='SOUNDS', name='Soundstage', tagline='Musicals, musicians and movies made of music.', pools={
        'sounds': movies(
            'The Umbrellas of Cherbourg (1964)', 'Phantom of the Paradise (1974)', 'Nashville (1975)', 'Perceval (1978)',
            'Koyaanisqatsi (1982)', 'Amadeus (1984)', 'Little Shop of Horrors (1986)', 'Aria (1987)', 'Pump Up the Volume (1990)',
            'Perfect Blue (1997)', 'O Brother, Where Art Thou? (2000)', 'Naqoyqatsi (2002)', 'Inside Llewyn Davis (2013)',
            'Whiplash (2014)', 'Song to Song (2017)', 'Shag (1989)'),
    }, dayparts=[dp('06:00', 'sounds')]),

    dict(num='293', call='NERV', name='Evangelion', tagline='Evangelion, Steins;Gate, FLCL and Golden Boy. Movies at 8.', pools={
        'eva': show('Neon Genesis Evangelion'),
        'films': movies(
            'Neon Genesis Evangelion: Death and Rebirth (1997)', 'Neon Genesis Evangelion: The End of Evangelion (1997)',
            'Evangelion: 1.0 You Are (Not) Alone (2007)', 'Evangelion: 2.0 You Can (Not) Advance (2009)',
            'Evangelion: 3.0 You Can (Not) Redo (2012)', 'Evangelion: 3.0+1.0 Thrice Upon a Time (2021)', order='sequential'),
        'flcl': show('FLCL'),
        'steins': show('Steins Gate', seasons=[1]),
        'goldenboy': show('Golden Boy'),
        'series': rotate('eva', 'steins', 'flcl', 'goldenboy'),
        'anifilms': movies(
            'Grave of the Fireflies (1988)', 'Ghost in the Shell (1995)', 'Perfect Blue (1997)', 'Tokyo Godfathers (2003)',
            'Paprika (2006)'),
    }, dayparts=[dp('06:00', 'series'), dp('20:00', 'films', hard=True), dp('22:00', 'series'),
                 dp('20:00', 'anifilms', hard=True, days=[5, 6])]),

    dict(num='294', call='DBALL', name='Dragon Ball', tagline='Goku, around the clock. Broly on Sunday nights.', pools={
        'db': show('Dragon Ball'),
        'broly': movies('Dragon Ball Super: Broly (2018)'),
    }, dayparts=[dp('06:00', 'db'), dp('20:00', 'broly', hard=True, days=[0]), dp('22:00', 'db', days=[0])]),

    dict(num='502', call='SAGA', name='Marathon', tagline='A different franchise every day, start to finish.', pools={
        'starwars': movies(
            'Star Wars: Episode IV - A New Hope (1977)', 'Star Wars: Episode V - The Empire Strikes Back (1980)',
            'Star Wars: Episode VI - Return of the Jedi (1983)', 'Star Wars: Episode I - The Phantom Menace (1999)',
            'Star Wars: Episode II - Attack of the Clones (2002)', 'Star Wars: Episode III - Revenge of the Sith (2005)',
            order='sequential'),
        'lotr': movies(
            'The Lord of the Rings: The Fellowship of the Ring (2001)', 'The Lord of the Rings: The Two Towers (2002)',
            'The Lord of the Rings: The Return of the King (2003)', order='sequential'),
        'halloween': HALLOWEEN_FRANCHISE,
        'evildead': movies('The Evil Dead (1983)', 'Evil Dead II (1987)', 'Army of Darkness (1992)', order='sequential'),
        'rebuild': movies(
            'Evangelion: 1.0 You Are (Not) Alone (2007)', 'Evangelion: 2.0 You Can (Not) Advance (2009)',
            'Evangelion: 3.0 You Can (Not) Redo (2012)', 'Evangelion: 3.0+1.0 Thrice Upon a Time (2021)', order='sequential'),
        'wangan': movies(
            'Freeway Speedway (1988)', 'Freeway Speedway 2 (1990)', 'Freeway Speedway 3 (1991)', 'Freeway Speedway 5 (1992)',
            'Megalopolis Express Way Trial 4 (1992)', 'Megalopolis Expressway Trial: Max (1996)', order='sequential'),
        'gremlins': movies('Gremlins (1984)', 'Gremlins 2: The New Batch (1990)', order='sequential'),
        'homealone': movies('Home Alone (1990)', 'Home Alone 2: Lost in New York (1992)', order='sequential'),
        'spidey': movies('Spider-Man (2002)', 'Spider-Man 2 (2004)', order='sequential'),
        'oceans': movies("Ocean's Eleven (2001)", "Ocean's Twelve (2004)", order='sequential'),
        'before': movies('Before Sunrise (1995)', 'Before Sunset (2004)', order='sequential'),
        'infected': movies('28 Days Later (2002)', '28 Weeks Later (2007)', order='sequential'),
        'chucky': movies("Child's Play (1988)", "Child's Play 2 (1990)", order='sequential'),
        'demons': movies('Demons (1985)', 'Demons 2 (1986)', order='sequential'),
        'fantasia': movies('The NeverEnding Story (1984)', 'The NeverEnding Story II: The Next Chapter (1990)', order='sequential'),
        'marathon': daily('starwars', 'lotr', 'halloween', 'evildead', 'rebuild', 'wangan', 'gremlins', 'homealone',
                          'spidey', 'oceans', 'before', 'infected', 'chucky', 'demons', 'fantasia'),
    }, dayparts=[dp('06:00', 'marathon')]),

    dict(num='503', call='PRIZE', name='Award Winners', tagline='Best Picture, Palme d\'Or, Golden Lion and Golden Bear.', pools={
        'prize': movies(
            'Ordet (1955)', 'Nights of Cabiria (1957)', 'Wild Strawberries (1957)', 'La Dolce Vita (1960)', 'Viridiana (1961)',
            'Lawrence of Arabia (1962)', '8½ (1963)', 'The Umbrellas of Cherbourg (1964)', 'Red Desert (1964)',
            'The Battle of Algiers (1966)', 'The Garden of the Finzi-Continis (1970)', 'The Godfather Part II (1974)',
            'Mephisto (1981)', 'Amadeus (1984)', 'Paris, Texas (1984)', 'The Mission (1986)', 'Cinema Paradiso (1988)',
            'Barton Fink (1991)', 'Underground (1995)', 'Taste of Cherry (1997)', 'Eternity and a Day (1998)',
            'All About My Mother (1999)', 'Gladiator (2000)', 'The Pianist (2002)',
            'The Lord of the Rings: The Return of the King (2003)', 'The Departed (2006)', 'No Country for Old Men (2007)',
            'A Separation (2011)', 'The Tree of Life (2011)', 'A Pigeon Sat on a Branch Reflecting on Existence (2014)',
            'Parasite (2019)', 'Drive My Car (2021)'),
    }, dayparts=[dp('06:00', 'prize')]),

    dict(num='521', call='THRILL', name='Thriller', tagline='Edge of your seat, every hour.', pools={
        'thrill': genre('Thriller'),
    }, dayparts=[dp('06:00', 'thrill')]),

    dict(num='523', call='CRIME', name='Crime Story', tagline='Heists, hits and the long arm of the law.', pools={
        'crime': genre('Crime'),
    }, dayparts=[dp('06:00', 'crime')]),

    dict(num='525', call='FANTASY', name='Fantasy', tagline='Other worlds, magic and myth.', pools={
        'fantasy': genre('Fantasy'),
    }, dayparts=[dp('06:00', 'fantasy')]),

    dict(num='529', call='ADVENTR', name='Adventure', tagline='Expeditions, quests and the far horizon.', pools={
        'adventure': genre('Adventure'),
    }, dayparts=[dp('06:00', 'adventure')]),

    dict(num='531', call='WEST', name='Frontier', tagline='Westerns and the edges of the map.', pools={
        'west': movies(
            'The Good, the Bad and the Ugly (1966)', 'Once Upon a Time in the West (1968)', 'Antonio das Mortes (1969)',
            'El Topo (1970)', 'Aguirre, the Wrath of God (1972)', 'Badlands (1973)', 'Days of Heaven (1978)',
            'Southern Comfort (1981)', 'Paris, Texas (1984)', 'The Milagro Beanfield War (1988)', 'Desperado (1995)',
            'The Assassination of Jesse James by the Coward Robert Ford (2007)', 'No Country for Old Men (2007)',
            'Valhalla Rising (2009)', "Meek's Cutoff (2010)", 'Jauja (2014)', 'Embrace of the Serpent (2015)',
            'Zama (2017)', 'The Rider (2018)'),
    }, dayparts=[dp('06:00', 'west')]),

    dict(num='533', call='TWIST', name='Mind Benders', tagline='Puzzles, twists and films that won\'t sit still.', pools={
        'twist': movies(
            'La Jetée (1962)', 'Solaris (1972)', 'F for Fake (1973)', 'Stalker (1979)', 'The Ninth Configuration (1980)',
            'Possession (1981)', 'Videodrome (1983)', 'Sans Soleil (1983)', 'Brazil (1985)', 'The Vanishing (1988)',
            'Close-Up (1990)', 'Twin Peaks: Fire Walk with Me (1992)', 'The Usual Suspects (1995)', 'Cure (1997)',
            'Funny Games (1997)', 'Lost Highway (1997)', 'Perfect Blue (1997)', 'Run Lola Run (1998)', 'The Sixth Sense (1999)',
            'Mulholland Drive (2001)', 'The Others (2001)', 'Vanilla Sky (2001)', 'Caché (2005)', 'Paprika (2006)',
            'Synecdoche, New York (2008)', 'Dogtooth (2009)', 'Enter the Void (2009)', 'Certified Copy (2010)',
            'Holy Motors (2012)', 'Under the Skin (2013)', 'Interstellar (2014)', 'Arrival (2016)'),
    }, dayparts=[dp('06:00', 'twist')]),

    dict(num='535', call='FISTS', name='Swords & Fists', tagline='Samurai, kung fu and the fight of the week.', pools={
        'fists': movies(
            'Seven Samurai (1954)', 'Harakiri (1962)', 'Lady Snowblood (1973)', 'Raging Bull (1980)', "The Boxer's Omen (1983)",
            'Police Story (1985)', 'Ran (1985)', 'Big Trouble in Little China (1986)', 'Bloodsport (1988)',
            'Miami Connection (1988)', 'Hard Boiled (1992)', 'Dobermann (1997)', 'Rush Hour (1998)', 'Blade (1998)',
            'Dead or Alive (1999)', 'Ghost Dog: The Way of the Samurai (1999)', 'Dead or Alive 2: Birds (2000)',
            'Crouching Tiger, Hidden Dragon (2000)', 'Gladiator (2000)', 'Ong-Bak (2003)', 'Valhalla Rising (2009)',
            'Monkey Man (2024)', 'The Smashing Machine (2025)'),
    }, dayparts=[dp('06:00', 'fists')]),

    dict(num='537', call='AFTDARK', name='After Dark', tagline='Late-night thrillers for grown-ups.', pools={
        'afterdark': movies(
            'Les Biches (1968)', 'La Piscine (1969)', 'Daughters of Darkness (1971)', 'Don Juan or If Don Juan Were a Woman (1973)',
            'Cat People (1982)', 'Summer Lovers (1982)', 'The Hunger (1983)', 'Body Double (1984)', 'Crimes of Passion (1984)',
            'Love Hotel (1985)', 'Erotic Ghost Story (1990)', 'Basic Instinct (1992)', 'Bad Lieutenant (1992)',
            'Jamon Jamon (1992)', 'The Crush (1993)', 'China Moon (1994)', 'Stealing Beauty (1996)', 'Lost Highway (1997)',
            'Wild Things (1998)', 'Trouble Every Day (2001)', 'Y Tu Mamá También (2001)', 'Enter the Void (2009)',
            'Helter Skelter (2012)', 'A Bigger Splash (2015)', 'The Love Witch (2016)'),
    }, dayparts=[dp('06:00', 'afterdark')]),

    dict(num='540', call='80S', name='Totally \'80s', tagline='Every film we have from the 1980s.', pools={
        'eighties': years(1980, 1989),
    }, dayparts=[dp('06:00', 'eighties')]),

    dict(num='541', call='90S', name='The \'90s', tagline='Every film we have from the 1990s.', pools={
        'nineties': years(1990, 1999),
    }, dayparts=[dp('06:00', 'nineties')]),

    dict(num='542', call='Y2K', name='Y2K', tagline='The 2000s, all of them.', pools={
        'aughts': years(2000, 2009),
    }, dayparts=[dp('06:00', 'aughts')]),

    dict(num='543', call='NEW', name='New Releases', tagline='The newest films in the library, 2015 on.', pools={
        'new': years(2015, 2100),
    }, dayparts=[dp('06:00', 'new')]),

    dict(num='569', call='HERLENS', name='Her Lens', tagline='Films directed by women.', pools={
        'her': movies(
            'The House Is Black (1963)', 'Daisies (1966)', 'A Whole Night (1982)', 'Fast Times at Ridgemont High (1982)',
            'Near Dark (1987)', 'Sweetie (1989)', 'Shag (1989)', 'Household Saints (1993)', 'Party Girl (1995)',
            'The Brady Bunch Movie (1995)', 'Strange Days (1995)', 'Ratcatcher (1999)', 'Beau Travail (2000)',
            'Trouble Every Day (2001)', 'Bend It Like Beckham (2002)', 'Under the Tuscan Sun (2003)', 'Wendy and Lucy (2008)',
            "Meek's Cutoff (2010)", 'Helter Skelter (2012)', 'The Love Witch (2016)', 'Zama (2017)', 'The Rider (2018)',
            'The Substance (2024)', 'Hamnet (2025)'),
    }, dayparts=[dp('06:00', 'her')]),

    dict(num='571', call='BRIT', name='Brit Cinema', tagline='Made in Britain.', pools={
        'brit': made_in('United Kingdom'),
    }, dayparts=[dp('06:00', 'brit')]),

    dict(num='573', call='ITALIA', name='Cinema Italia', tagline='Fellini, Leone, Argento and company.', pools={
        'italia': made_in('Italy'),
    }, dayparts=[dp('06:00', 'italia')]),

    dict(num='575', call='BERLIN', name='German Cinema', tagline='Herzog, Fassbinder, Wenders and the new wave.', pools={
        'berlin': made_in('Germany'),
    }, dayparts=[dp('06:00', 'berlin')]),

    # ── horror ──
    dict(num='616', call='GIALLO', name='Giallo', tagline='Italian horror and European nightmares.', pools={
        'giallo': movies(
            'Diabolique (1955)', 'Daughters of Darkness (1971)', 'Suspiria (1977)', 'Alucarda (1977)',
            'Beauty and the Beast (1978)', 'The Visitor (1979)', 'Cannibal Holocaust (1980)',
            'House on the Edge of the Park (1980)', 'Inferno (1980)', 'The Beyond (1981)', 'Possession (1981)',
            'Tenebrae (1982)', 'Demons (1985)', 'Phenomena (1985)', 'Demons 2 (1986)', 'Poison for the Fairies (1986)',
            'Opera (1987)', 'Slugs (1988)', 'The Church (1989)', 'Nightmare Beach (1989)', 'Santa Sangre (1989)',
            'Cemetery Man (1994)', 'She-Shaman (1996)', 'Trouble Every Day (2001)'),
    }, dayparts=[dp('06:00', 'giallo')]),

    dict(num='619', call='DRIVEIN', name='Drive-In', tagline='Creature features, splatter and B-movie fun.', pools={
        'drivein': movies(
            'Dark Star (1974)', 'The Doberman Gang (1972)', 'Flash Gordon (1980)', 'Prom Night (1980)',
            'The Evil Dead (1983)', 'Butcher, Baker, Nightmare Maker (1981)', 'An American Werewolf in London (1981)',
            'My Bloody Valentine (1981)', 'Halloween III: Season of the Witch (1982)', 'Gremlins (1984)',
            'Re-Animator (1985)', 'The Return of the Living Dead (1985)', 'The Midnight Hour (1985)', 'Demons (1985)',
            'From Beyond (1986)', 'Little Shop of Horrors (1986)', 'Bad Taste (1987)', 'Evil Dead II (1987)',
            'Street Trash (1987)', "Child's Play (1988)", 'Destroyer (1988)', 'Killer Klowns from Outer Space (1988)',
            'Miami Connection (1988)', 'Slugs (1988)', 'Nightmare Beach (1989)', 'Arachnophobia (1990)',
            "Child's Play 2 (1990)", 'Gremlins 2: The New Batch (1990)', 'Army of Darkness (1992)', 'Braindead (1992)',
            'Body Melt (1994)', 'Cemetery Man (1994)', 'Blade (1998)', 'Wild Zero (1999)', 'Resident Evil (2002)',
            'House of 1000 Corpses (2003)', 'Drag Me to Hell (2009)', 'Terrifier 3 (2024)'),
    }, dayparts=[dp('06:00', 'drivein')]),

    dict(num='622', call='XTREME', name='Asia Extreme', tagline='J-horror, Miike and the edge of Asian cinema.', pools={
        'xtreme': movies(
            'A Page of Madness (1926)', 'Jigoku (1960)', 'Funeral Parade of Roses (1969)', "The Boxer's Omen (1983)",
            'Sweet Home (1989)', 'Erotic Ghost Story (1990)', 'Necronomicon: Book of Dead (1993)', 'Cure (1997)',
            'Perfect Blue (1997)', 'Rainy Dog (1997)', 'Audition (1999)', 'Dead or Alive (1999)', 'Wild Zero (1999)',
            'Dead or Alive 2: Birds (2000)', 'Memories of Murder (2003)', 'Oldboy (2003)', 'Occult (2009)',
            'Bad Film (2012)', 'Helter Skelter (2012)', 'Videophobia (2020)'),
    }, dayparts=[dp('06:00', 'xtreme')]),

    dict(num='625', call='SLASH', name='Slasher', tagline='Masks, knives and final girls.', pools={
        'slash': movies(
            'Halloween (1978)', 'Prom Night (1980)', 'Halloween II (1981)', 'My Bloody Valentine (1981)',
            'Butcher, Baker, Nightmare Maker (1981)', 'Tenebrae (1982)', 'Phenomena (1985)', 'Opera (1987)',
            'White of the Eye (1987)', "Child's Play (1988)", 'Destroyer (1988)',
            'Halloween 4: The Return of Michael Myers (1988)', 'Nightmare Beach (1989)', "Child's Play 2 (1990)",
            'Halloween: The Curse of Michael Myers (1995)', 'Halloween H20: 20 Years Later (1998)',
            'House of 1000 Corpses (2003)', 'The Hills Have Eyes (2006)', 'The Strangers (2008)', 'Terrifier 3 (2024)'),
    }, dayparts=[dp('06:00', 'slash')]),

    dict(num='628', call='MONSTER', name='Creature Feature', tagline='Monsters, mutants, werewolves and worse.', pools={
        'monster': movies(
            'Shivers (1975)', 'Beauty and the Beast (1978)', 'The Brood (1979)', 'The Evil Dead (1983)',
            'An American Werewolf in London (1981)', 'Cat People (1982)', 'The Thing (1982)', 'The Hunger (1983)',
            'Gremlins (1984)', 'The Company of Wolves (1984)', 'Demons (1985)', 'Re-Animator (1985)',
            'The Return of the Living Dead (1985)', 'Demons 2 (1986)', 'From Beyond (1986)', 'The Fly (1986)',
            'Bad Taste (1987)', 'Evil Dead II (1987)', 'Near Dark (1987)', 'Killer Klowns from Outer Space (1988)',
            'Slugs (1988)', 'Arachnophobia (1990)', 'Gremlins 2: The New Batch (1990)', 'Army of Darkness (1992)',
            'Braindead (1992)', 'Blade (1998)', 'Wild Zero (1999)', 'The Little Vampire (2000)', 'Resident Evil (2002)',
            '28 Days Later (2002)', '28 Weeks Later (2007)', 'Under the Skin (2013)'),
    }, dayparts=[dp('06:00', 'monster')]),

    dict(num='631', call='OCCULT', name='Witching Hour', tagline='Witches, devils, curses and cults.', pools={
        'occult': movies(
            'The Seventh Seal (1957)', 'Jigoku (1960)', "Rosemary's Baby (1968)", 'The Exorcist (1973)', 'The Omen (1976)',
            'Suspiria (1977)', 'Alucarda (1977)', 'The Visitor (1979)', 'Inferno (1980)', 'The Beyond (1981)',
            'Halloween III: Season of the Witch (1982)', "The Boxer's Omen (1983)", 'Hellraiser (1987)',
            'Prince of Darkness (1987)', 'The Church (1989)', 'Santa Sangre (1989)', 'Erotic Ghost Story (1990)',
            'Necronomicon: Book of Dead (1993)', 'She-Shaman (1996)', 'Cure (1997)', 'Constantine (2005)',
            'Drag Me to Hell (2009)', 'Occult (2009)', 'The Love Witch (2016)', 'Hereditary (2018)', 'Longlegs (2024)'),
    }, dayparts=[dp('06:00', 'occult')]),

    dict(num='666', call='SHOCK', name='Shock Theater', tagline='Horror, 24 hours. Classics at 8, slashers at 11.', pools={
        'horror': HORROR,
        'classics': movies(
            'Rosemary\'s Baby (1968)', 'The Exorcist (1973)', 'The Omen (1976)', 'Suspiria (1977)', 'Halloween (1978)',
            'The Brood (1979)', 'The Shining (1980)', 'The Fog (1980)', 'The Evil Dead (1983)', 'The Thing (1982)',
            'Videodrome (1983)', 'The Fly (1986)', 'Hellraiser (1987)', 'Near Dark (1987)', 'Prince of Darkness (1987)',
            'The Vanishing (1988)', 'Cure (1997)', 'Audition (1999)', 'The Others (2001)', '28 Days Later (2002)',
            'Hereditary (2018)', 'Longlegs (2024)', 'The Substance (2024)', "The Devil's Backbone (2001)",
            'Under the Skin (2013)'),
        'slashers': movies(
            'Halloween (1978)', 'Prom Night (1980)', 'My Bloody Valentine (1981)', 'Halloween II (1981)',
            'Butcher, Baker, Nightmare Maker (1981)', 'Tenebrae (1982)', "Child's Play (1988)",
            'Halloween 4: The Return of Michael Myers (1988)', 'Opera (1987)', 'Nightmare Beach (1989)',
            "Child's Play 2 (1990)", 'Halloween: The Curse of Michael Myers (1995)',
            'Halloween H20: 20 Years Later (1998)', 'House of 1000 Corpses (2003)', 'The Hills Have Eyes (2006)',
            'The Strangers (2008)', 'Terrifier 3 (2024)', 'Destroyer (1988)'),
    }, dayparts=[dp('06:00', 'horror'), dp('20:00', 'classics'), dp('23:00', 'slashers'), dp('01:00', 'horror')]),
    # ── the cozy channels: made up, so after the real networks (Christmas is channel 2) ──
    # Films all day; weekend-morning cartoons; Sunday at 8, the library's holiday episodes
    dict(num='629', call='AUTUMN', name='Cozy Autumn', ads='general',
         tagline='Sweaters, falling leaves and something warm to drink. Holiday episodes Sundays at 8.', pools={
        'films': movies(
            'The Spirit of the Beehive (1973)', 'The NeverEnding Story (1984)', 'Planes, Trains & Automobiles (1987)',
            'The Princess Bride (1987)', 'Withnail and I (1987)', 'Beetlejuice (1988)', 'Dead Poets Society (1989)',
            'When Harry Met Sally... (1989)', 'Hocus Pocus (1993)', 'Halloweentown (1998)', "You've Got Mail (1998)",
            'Autumn in New York (2000)', 'The Little Vampire (2000)', 'The Others (2001)', 'Big Fish (2003)',
            'Sideways (2004)', 'Fallen Leaves (2023)'),
        'courage': show('Courage the Cowardly Dog'),
        'scooby': show("What's New, Scooby-Doo?"),
        'toons': rotate('courage', 'scooby'),
        'november': tapes('cn98', fallback='toons', ads='cn'),
        # Halloween and Thanksgiving on Wisteria Lane, in Mystery Inc.'s van and in Louie's New York
        'hw_scooby': show("What's New, Scooby-Doo?", episodes=[(2, 6)]),
        'hw_louie': show('Louie (2010)', episodes=[(2, 10)]),
        'hw_dh': show('Desperate Housewives', episodes=[(4, 6), (7, 8)]),
    }, dayparts=[
        dp('06:00', 'films'),
        dp('07:00', 'toons', hard=True, days=[6]), dp('10:00', 'films', days=[6]),
        dp('07:00', 'november', hard=True, days=[0]), dp('09:30', 'films', days=[0]),
        dp('20:00', 'hw_scooby', hard=True, days=[0]), dp('20:30', 'hw_louie', days=[0]),
        dp('21:00', 'hw_dh', days=[0]), dp('23:00', 'films', days=[0]),
    ]),
    # Christmas is channel 2, the first stop on the dial. Every film in the library that's set at
    # Christmas: the stocking all day, the naughty list after 10 (Christmas with a body count or a
    # bar tab), holiday cartoons weekend mornings, the library's holiday episodes Sundays at 8, and
    # a New Year's Eve double feature.
    dict(num='2', call='XMAS', name='Christmas', ads='christmas',
         tagline='Christmas movies around the clock. Holiday cartoons weekend mornings, holiday episodes Sundays at 8, '
                 'the naughty list after 10.', pools={
        'films': movies(
            "It's a Wonderful Life (1946)", 'How the Grinch Stole Christmas! - The Ultimate Edition (1966)', 'Gremlins (1984)',
            'Christmas Vacation (1989)', 'Home Alone (1990)', 'Edward Scissorhands (1990)',
            'Home Alone 2: Lost in New York (1992)', 'The Muppet Christmas Carol (1992)', 'Miracle on 34th Street (1994)',
            'Smoke (1995)', 'Stepmom (1998)', 'How the Grinch Stole Christmas (2000)', 'Love Actually (2003)',
            'Tokyo Godfathers (2003)', 'The Holdovers (2023)'),
        'naughty': movies(
            'Gremlins (1984)', 'Brazil (1985)', 'The Long Kiss Goodnight (1996)', 'Go (1999)', 'Bad Santa (2003)',
            'Kiss Kiss Bang Bang (2005)', 'Tangerine (2015)', 'Terrifier 3 (2024)'),
        # December 2004: Grandma Got Run Over by a Reindeer on CN, Mickey's Once Upon a Christmas on Disney
        'holiday04': tapes('cn04', fallback='films', ads='christmas'),  # cn04 went dark on archive.org: films stand in
        'xm_scooby': show("What's New, Scooby-Doo?", episodes=[(1, 10)]),
        'xm_louie': show('Louie (2010)', episodes=[(3, 13)]),
        'xm_dh': show('Desperate Housewives', episodes=[(3, 10), (6, 10)]),
        # New Year's Eve: a party in 1988, then the last night of 1999
        'nye': movies('When Harry Met Sally... (1989)', 'Strange Days (1995)', order='sequential'),
    }, dayparts=[
        dp('06:00', 'films'),
        dp('09:00', 'holiday04', hard=True, days=[0, 6]), dp('11:30', 'films', days=[0, 6]),
        dp('20:00', 'xm_scooby', hard=True, days=[0]), dp('20:30', 'xm_louie', days=[0]), dp('21:00', 'xm_dh', days=[0]),
        dp('22:00', 'naughty'),
    ], seasons=[
        dict(name="New Year's Eve", **{'from': '12-31', 'to': '12-31'},
             dayparts=[dp('06:00', 'films'), dp('20:00', 'nye', hard=True), dp('00:30', 'naughty')]),
    ]),
]

# In Downloads, not yet in Plex. They join these channels once Plex picks them up.
PENDING = {
    'Boogie Nights (1997)': ['PRIME', 'VHS', 'AUTEUR'],
    'The Master (2012)': ['PRIME', 'INDIE', 'AUTEUR'],
    'Thief (1981)': ['NOIR', 'ACTION', 'VHS'],
}


# Shot in English (or usually released dubbed) even though Plex lists only non-English
# production countries, so they don't need subtitles.
ENGLISH_LANGUAGE = {
    'Ghost Dog: The Way of the Samurai (1999)', 'Inferno (1980)', 'The Beyond (1981)', 'Phenomena (1985)',
    'Tenebrae (1982)', 'Opera (1987)', 'The Visitor (1979)', 'Cannibal Holocaust (1980)',
    'House on the Edge of the Park (1980)', 'Nightmare Beach (1989)', 'Demons (1985)', 'Demons 2 (1986)',
    'The Church (1989)', 'Cemetery Man (1994)', 'Slugs (1988)', 'Daughters of Darkness (1971)', 'Santa Sangre (1989)',
    'Possession (1981)', 'Necronomicon: Book of Dead (1993)', 'Resident Evil (2002)', 'Incendies (2010)',
    'The Little Vampire (2000)', 'The NeverEnding Story (1984)', 'The NeverEnding Story II: The Next Chapter (1990)',
    'Under the Volcano (1984)', 'Babel (2006)', 'Melancholia (2011)', 'The Substance (2024)', 'Smoke (1995)',
    'Dobermann (1997)', 'The Pianist (2002)', 'The Good, the Bad and the Ugly (1966)',
    'Once Upon a Time in the West (1968)', 'The Holy Mountain (1973)', 'There Be Dragons (2011)', 'Suspiria (1977)',
    'Aria (1987)',
}


# ── real networks ─────────────────────────────────────────────────────────────
# Library channels become the 2000s cable networks they most resemble, on the numbers
# DirecTV gave them in the TiVo years: its own lineup of mid-2005 (directv.com's package
# chart, July 1 2005, and lineup PDF of 5/09/05, via the Wayback Machine). Spike was 325
# and Court TV 203 then; Trio (315) left at the end of 2004; Ovation (274) and Chiller (257)
# arrived in 2007, on these numbers. (The Golf Channel, DirecTV 605, is on 9 by the user's
# choice, beside the golf weather on 8.) Networks DirecTV never carried (Anime Network,
# Funimation, KTLA, Showtime Beyond, the international channels, FEARnet, Monsters HD) come
# after the real ones, from 611, with the made-up channels.
# ads: which commercial pool fills the gaps between programs (None = commercial-free, as
# premium channels and Disney were). Value 'DROP' removes a channel whose shows moved elsewhere.
NETWORKS = {
    '229': ('290', 'DISNEY', 'Disney Channel', 'DISNEY.png', None),
    '231': ('331', 'MTV', 'MTV', 'MTV.png', 'general'),
    '233': ('312', 'HALMRK', 'Hallmark Channel', 'HALMRK.png', 'general'),
    '235': ('252', 'LIFE', 'Lifetime', 'LIFE.png', 'general'),
    '237': ('531', 'ENCDRAM', 'Encore Drama', 'ENCDRAM.png', None),
    '241': ('614', 'KTLA', 'KTLA 5 Los Angeles', 'KTLA.png', 'general'),
    '249': ('249', 'COMEDY', 'Comedy Central', 'COMEDY.png', 'general'),
    '252': ('335', 'VH1', 'VH1', 'VH1.png', 'general'),
    '265': ('278', 'DSC', 'Discovery Channel', 'DSC.png', 'general'),
    '271': ('277', 'TRAV', 'Travel Channel', 'TRAV.png', 'general'),
    '280': ('244', 'SCIFI', 'Sci Fi Channel', 'SCIFI.png', 'general'),
    '290': 'DROP',  # its anime now airs on Cartoon Network (Toonami, [adult swim])
    '527': ('269', 'HISTORY', 'The History Channel', 'HISTORY.png', 'general'),
    '293': ('612', 'ANIMENW', 'Anime Network', 'ANIMENW.png', 'general'),
    '294': ('613', 'FUNI', 'Funimation Channel', 'FUNI.png', 'kids'),
    '296': ('273', 'BRAVO', 'Bravo', 'BRAVO.png', 'general'),
    '300': ('311', 'ABCFAM', 'ABC Family', 'ABCFAM.png', 'general'),
    '501': ('501', 'HBO', 'HBO', 'HBO.png', None),
    '502': ('245', 'TNT', 'TNT', 'TNT.png', 'general'),
    '503': ('520', 'STARZ', 'Starz', 'STARZ.png', None),
    '504': ('512', 'MAX', 'Cinemax', 'MAX.png', None),
    '506': ('256', 'TCM', 'Turner Classic Movies', 'TCM.png', None),
    '507': ('254', 'AMC', 'AMC', 'AMC.png', 'general'),
    '510': ('325', 'SPIKE', 'Spike TV', 'SPIKE.png', 'general'),
    '513': ('544', 'TMC', 'The Movie Channel', 'TMC.png', None),
    '516': ('530', 'ENCMYST', 'Encore Mystery', 'ENCMYST.png', None),
    '519': ('537', 'SHO', 'Showtime', 'SHO.png', None),
    '521': ('242', 'USA', 'USA Network', 'USA.png', 'general'),
    '523': ('203', 'COURT', 'Court TV', 'COURT.png', 'general'),
    '525': ('615', 'SHOBYND', 'Showtime Beyond', 'SHOBYND.png', None),
    '529': ('247', 'TBS', 'TBS', 'TBS.png', 'general'),
    '531': ('529', 'ENCWEST', 'Encore Westerns', 'ENCWEST.png', None),
    '533': ('549', 'SUNDANC', 'Sundance Channel', 'SUNDANC.png', None),
    '535': ('532', 'ENCACT', 'Encore Action', 'ENCACT.png', None),
    '537': ('513', 'MOREMAX', 'MoreMax', 'MOREMAX.png', None),
    '540': ('526', 'ENCORE', 'Encore', 'ENCORE.png', None),
    '541': ('248', 'FX', 'FX', 'FX.png', 'general'),
    '542': ('547', 'FLIX', 'Flix', 'FLIX.png', None),
    '543': ('502', 'HBO2', 'HBO2', 'HBO2.png', None),
    '551': ('616', 'TV5', 'TV5', 'TV5.png', 'general'),
    '553': ('274', 'OVATION', 'Ovation', 'OVATION.svg', 'general'),
    '557': ('618', 'TVJAPAN', 'TV Japan', 'TVJAPAN.png', 'general'),
    '559': ('619', 'AZN', 'AZN Television', 'AZN.png', 'general'),
    '561': ('423', 'CINELAT', 'Cine Latino', 'CINELAT.svg', 'general'),
    '565': ('315', 'TRIO', 'Trio', 'TRIO.svg', 'general'),
    '567': ('550', 'IFC', 'IFC', 'IFC.png', None),
    '569': ('251', 'OXYGEN', 'Oxygen', 'OXYGEN.png', 'general'),
    '571': ('264', 'BBCA', 'BBC America', 'BBCA.png', 'general'),
    '573': ('621', 'RAI', 'Rai International', 'RAI.png', 'general'),
    '575': ('622', 'DW', 'DW-TV', 'DW.png', 'general'),
    '625': ('626', 'FEARNET', 'FEARnet', 'FEARNET.png', 'general'),
    '628': ('627', 'MONSTR', 'Monsters HD', 'MONSTR.png', 'general'),
    '666': ('257', 'CHILLER', 'Chiller', 'CHILLER.png', 'general'),
}
# made-up channels keep their names and run the general ad pool, after the real channels
MADE_UP_ADS = 'general'
MADE_UP = {'239': '611', '555': '617', '563': '620', '616': '623', '619': '624', '622': '625', '631': '628'}

# Where commercials come from, per pool:
#   path   a folder (every video in it is one spot) or a reel of breaks
#   split  True for a reel: it is cut into spots at the black frames between them
#   skip   titles to leave out (local news and network promos don't belong on cable)
#   only   keep just these titles
SKIP_GENERAL = (r'(?i)promo|bumper|news|tonight|jepordy|letterman|\bcbs\b|abc sports|fox23|wmht|wrgb|wten|radio 810|'
                r'star gazer|\bdup\b|bad audio|bad video|private lines')
KID_SPOTS = (r'(?i)cereal|cherrios|chex|grahams|tootsie|tictac|trident|milkfuls|dragontales|chuck e|pizza|hot pockets|'
             r'disney|pillsbury|sunny delight|hershey|nestle|pepsi|campbell|old el paso|kfc|walmart|thomas|quaker|toaster')
AD_SOURCES = {
    'general': [dict(path='Commercials', skip=SKIP_GENERAL)],
    'kids': [dict(path='Commercials/Nickelodeon/youtube-8rQYE-JXmss', split=True),
             dict(path='Commercials/Nickelodeon/nickelodeon-2001-01-15-rugrats-10th-anniversary-marathon-commercials-bumps', split=True),
             dict(path='Commercials', skip=SKIP_GENERAL, only=KID_SPOTS)],
    'nickatnite': [dict(path='Commercials/Nickelodeon/retro-nick-at-nite-tv-ads-2000', split=True),
                   dict(path='Commercials/Nickelodeon/NickAtNiteDecember2002Commercials', split=True)],
    'adultswim': [dict(path='Commercials/Adult Swim/Bumps')],
}
# Cartoon Network: the kids' spots, with CN's own bumpers between them
AD_SOURCES['cn'] = [*AD_SOURCES['kids'], dict(path='Commercials/Cartoon Network/CN Bumper Archive (480p)')]
# Cozy Christmas: Nick at Nite's December 2002 breaks among the rest
AD_SOURCES['christmas'] = [AD_SOURCES['nickatnite'][1], *AD_SOURCES['general']]

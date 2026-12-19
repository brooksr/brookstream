"""Build long_cases.json and tricky_cases.json: full-length fictional episodes for telling ad detectors apart.

Everything here is invented. The episodes are long (15 to 35 minutes) so a detector has to find a few
ad breaks among hundreds of lines, and they mix in reads that never say "sponsor", promos for other
shows, pre- and post-rolls, back-to-back sponsors, reads that flow straight into the show, speech-to-text
noise, and content that talks about companies, codes and advertising without being an ad.

    python3 build_long.py            # rewrite both files
    python3 build_long.py --check    # fail if either file is out of date

tricky_cases.json is the harder group: complete fake ads that the show reads as material (a comedy
sketch, a 1958 radio commercial, a student's ad, a rant quoting another show's ad), short brand spots
with no code or web address, and ads dropped into the middle of a topic with no lead-in.
"""
import json
import random
import re
import sys
from pathlib import Path

WORDS_PER_SECOND = 2.6
PAUSE = 0.4

TOPICS = {
    'bees': ('Keeping bees on a city roof', [
        "Our first hive went up on the library roof in April, right next to the old water tank.",
        "The building manager was nervous until we showed him how calm a strong colony can be.",
        "A hive in spring is mostly young bees, and young bees almost never sting.",
        "The real danger on a roof is wind, so we strapped the boxes to a pallet.",
        "By June the colony had filled two boxes, and we had to add a third.",
        "City bees have a surprising advantage, because street trees bloom one after another.",
        "Lindens in particular gave us a pale honey that tasted a little like mint.",
        "We weigh the hive every Sunday with a luggage scale hooked under the back edge.",
        "When the weight stops climbing, you know the flowers in the neighborhood are done.",
        "The hardest lesson was swarming, which happens when a colony runs out of room.",
        "One morning half of them left and settled on a bus shelter across the street.",
        "A neighbor filmed us coaxing them into a cardboard box with a soft brush.",
        "Mites are the long-term problem, and you have to count them every month.",
        "We use a sugar roll test, which sounds odd but does not hurt the bees.",
        "In August the colony gets defensive, so we inspect early in the morning.",
        "Winter on a roof means a windbreak and a little insulation on top.",
        "We lost one hive in February and opened it to learn what went wrong.",
        "The cluster had starved a few inches away from full frames of honey.",
    ]),
    'bridges': ('How old bridges are inspected', [
        "The inspector we followed has looked at more than four hundred bridges.",
        "She starts every visit from underneath, because that is where water does damage.",
        "Rust stains running down concrete usually mean steel is corroding inside.",
        "She taps the deck with a small hammer and listens for a hollow sound.",
        "A dull thud can mean the concrete has separated from the rebar below.",
        "Expansion joints are the parts that fail first on most older bridges.",
        "They let the deck grow and shrink with the seasons, and they collect grit.",
        "On a hot afternoon a long steel span can be several inches longer than at dawn.",
        "Bearings sit under the beams and let them slide a little as they move.",
        "When a bearing seizes, the force goes somewhere it was never designed to go.",
        "Drones help now, but she still climbs to the places that matter most.",
        "Each piece gets a rating from nine down to zero in the state database.",
        "A four does not mean the bridge is unsafe, only that it needs attention soon.",
        "Load postings are the signs that tell heavy trucks to take another road.",
        "Scour is the word for river water carving away the soil around a pier.",
        "After a big flood, crews sometimes check piers with sonar from a small boat.",
        "The oldest bridge on her list was built of stone in eighteen sixty.",
        "It has outlasted three steel bridges that were built beside it.",
    ]),
    'lighthouse': ('Life at a lighthouse station', [
        "The keeper's logbook from nineteen twelve is the heart of this story.",
        "Every night he wrote down the weather, the ships he saw, and the oil he burned.",
        "The lamp had to be wound by hand every four hours so the lens kept turning.",
        "His daughter took the late watch when she turned fourteen.",
        "In storms the spray reached the gallery, sixty feet above the rocks.",
        "Supplies arrived by boat once a month, if the sea allowed it.",
        "One winter the boat could not land for seven weeks.",
        "They ate salted fish and the potatoes they grew in a walled garden.",
        "The fog signal was a steam whistle that took an hour to heat up.",
        "Sailors learned each station by the pattern of its flashes.",
        "This one gave two short flashes and then a long dark pause.",
        "The lens was made in France and shipped in crates packed with straw.",
        "Each glass prism was ground by hand and fitted into a brass frame.",
        "When the station was automated in the sixties, the family moved inland.",
        "The daughter later said she never slept well without the lamp turning.",
        "Today the tower is a museum, and the lens still sits in the lantern room.",
        "Volunteers polish the brass every Saturday morning.",
        "You can still read the keeper's pencil marks on the wall by the stairs.",
    ]),
    'compost': ('A town that composts everything', [
        "Five years ago the town started collecting food scraps at the curb.",
        "Every house got a small green bin and a roll of paper liners.",
        "The trucks bring it all to a field behind the water treatment plant.",
        "There it goes into long rows called windrows, about six feet high.",
        "A machine that looks like a giant paint roller turns the rows every week.",
        "The inside of a healthy row reaches the temperature of a hot bath.",
        "That heat is what kills weed seeds and most of the bad bacteria.",
        "After about three months the scraps have turned into dark crumbly soil.",
        "Residents can pick it up for free every spring from a big pile by the gate.",
        "The biggest problem is plastic, especially produce stickers.",
        "Volunteers pick stickers out of the finished compost with tweezers.",
        "The town now sends letters to households that keep putting bags in the bin.",
        "Schools joined in year two, and lunchrooms now sort scraps at every table.",
        "The amount of trash going to the landfill dropped by almost a third.",
        "That saved enough in fees to pay for the trucks within four years.",
        "Neighboring towns now send their own scraps here for a small charge.",
        "In winter the rows steam in the cold, and people stop to take pictures.",
        "The manager says the smell is mostly a sign that a row needs turning.",
    ]),
    'telescope': ('Building a backyard telescope', [
        "The mirror is the whole telescope, and everything else just holds it.",
        "We ground ours from a disk of glass using two kinds of grit and a lot of patience.",
        "You walk around a barrel, pushing the glass back and forth in long strokes.",
        "After twelve hours of grinding, the surface was a shallow curve.",
        "Polishing took another twenty hours with a pad made of pitch.",
        "To test it, you shine a tiny light at the mirror and watch the shadows.",
        "A perfect curve turns dark all at once when you cut the light with a razor.",
        "Ours had a slightly turned edge, which blurs stars near the outside.",
        "We fixed most of it with short strokes around the rim.",
        "The tube is a cardboard concrete form, painted black on the inside.",
        "The base is plywood with Teflon pads, so it swings smoothly by hand.",
        "First light was Saturn, low over the neighbor's garage.",
        "The rings were sharp enough that my son gasped.",
        "We could see the shadow of the planet falling across the rings.",
        "Jupiter's moons moved noticeably over the course of one evening.",
        "Light pollution limits faint galaxies, but planets do not care much.",
        "The whole telescope cost less than a good pair of binoculars.",
        "Now three other families on the street are grinding mirrors in their garages.",
    ]),
    'kayak': ('Paddling a slow river', [
        "We put in at the old mill dam just after sunrise.",
        "The river is barely moving here, so you paddle every stroke.",
        "Herons stand in the shallows and lift off only when you get close.",
        "Around the first bend there is a beaver dam we had to drag over.",
        "The trick is to step out onto the dam itself, not into the mud beside it.",
        "By mid-morning we were in a stretch with no roads and no houses at all.",
        "The water turned the color of tea from the leaves upstream.",
        "We stopped for lunch on a gravel bar covered with deer tracks.",
        "In the afternoon the wind came up from behind us, which almost never happens.",
        "A fallen sycamore blocked the channel, and we found a gap along the left bank.",
        "You have to read the current around strainers like that very carefully.",
        "A strainer lets water through and stops everything else, including people.",
        "The last few miles pass under a railroad bridge and two farm crossings.",
        "We saw a family of otters sliding down a mud bank.",
        "My partner counted forty-one turtles on logs over the whole trip.",
        "We took out at the county park just as the light turned orange.",
        "The whole run was fourteen miles, and we were sore for two days.",
        "Next spring we want to try it at high water with a guide.",
    ]),
    'typewriter': ('Repairing old typewriters', [
        "The shop has about three hundred machines stacked on wooden shelves.",
        "Most of them came from estate sales and school basements.",
        "The owner can tell the decade of a typewriter by the sound of its bell.",
        "Nearly every problem is old oil that has turned into a kind of varnish.",
        "He soaks the whole frame in a solvent bath overnight.",
        "Then he blows it dry with compressed air and oils only a few points.",
        "Too much oil is worse than none, because it collects dust.",
        "Rubber platens harden over the years and have to be recovered.",
        "He sends those to a man two states away who still has the right machine.",
        "Typefaces vary more than people expect, even within one brand.",
        "Some machines from the fifties have a cursive face for letters.",
        "Students come in now wanting a machine that has no screen at all.",
        "He sells about ten a month, mostly to people under thirty.",
        "Ribbons are still made, though most are nylon instead of silk.",
        "The rarest machine on his shelf has keys for a shorthand alphabet.",
        "He will not sell it, but he lets visitors type a line on it.",
        "His advice is to type a page every week so the parts keep moving.",
        "A typewriter that sits for years is the one that ends up on his bench.",
    ]),
    'chess': ('How a chess opening got its name', [
        "The opening we are talking about today was named after a small seaside club.",
        "Its members played it for decades before anyone wrote it down.",
        "A visiting champion lost to it twice in one afternoon and asked what it was called.",
        "Nobody had a name for it, so he named it after the club.",
        "The idea is to give up a pawn early in exchange for fast development.",
        "Computer engines hated it for years and called it a clear mistake.",
        "Then a newer engine found a quiet move on the eleventh turn that saves the position.",
        "Since then it has shown up in a few top games as a surprise weapon.",
        "Club players like it because the opponent is usually out of book by move six.",
        "The danger is that if you misremember the order, you are simply a pawn down.",
        "Our guest learned it from her grandfather, who played at that very club.",
        "She said he kept a notebook of every game he won with it.",
        "The notebook ends in nineteen seventy, the year the club closed.",
        "She brought the notebook to the studio, and the pages are soft from handling.",
        "Some of the games have little drawings of the sea in the margins.",
        "She is donating it to a chess library next month.",
        "We played through one game on air, and it took nineteen moves.",
        "The final move is a rook sacrifice that still makes her laugh.",
    ]),
    'trees': ('Counting street trees', [
        "Every summer volunteers count every tree on every street in the city.",
        "They measure the trunk at chest height with a cloth tape.",
        "They note the species, the condition, and any damage from cars or mowers.",
        "The count found that one kind of maple makes up a quarter of all trees.",
        "That is risky, because one disease could wipe out a whole neighborhood's shade.",
        "So the city now plants at least eight species on every block.",
        "Hot neighborhoods get priority, because shade lowers the temperature on the street.",
        "On a July afternoon a shaded sidewalk can be twenty degrees cooler.",
        "Young trees need water every week for their first three summers.",
        "Neighbors sign up to adopt a tree and get a reminder text when it is dry.",
        "The adopted trees survive at nearly twice the rate of the others.",
        "The oldest tree in the count is an oak by the old courthouse.",
        "It was already big in photos from the eighteen nineties.",
        "Its roots have lifted the sidewalk, and the city built a little bridge over them.",
        "Volunteers say the best part is meeting people who come out to ask questions.",
        "Kids especially want to know how old each tree is.",
        "You cannot tell exactly without a core sample, so they guess from the trunk.",
        "The count's map is public, and you can look up any tree by address.",
    ]),
    'pottery': ('Firing a wood kiln', [
        "The kiln is a long brick tunnel built into a hillside.",
        "Loading it takes two days, and every pot has a planned place.",
        "Pots near the firebox get covered in ash, which melts into glaze.",
        "Pots at the back come out cleaner and quieter in color.",
        "A firing lasts five days, and someone stokes it every few minutes.",
        "The crew works in shifts, and the night shift is the most popular.",
        "They burn about six cords of wood, mostly pine slabs from a local mill.",
        "Temperature is read with cones, little clay pyramids that bend when it is hot enough.",
        "Watching a cone slump through a spy hole is the high point of a shift.",
        "After the last stoke, the kiln cools for another five days.",
        "Opening day is like a holiday, and people drive in from three states.",
        "Some pots crack, some fuse to their shelves, and a few are extraordinary.",
        "The potter says you only control about half of what happens.",
        "The ash leaves runs of green glass that no one could paint on.",
        "She keeps a few failed pots on a shelf to remember the bad firings.",
        "The best piece from this firing is a tall jar with a streak of orange flashing.",
        "It came from a spot near the side wall where the flame curls back.",
        "She is already planning to put a jar there again next spring.",
    ]),
}

TALK = [
    "Right, that makes sense.", "Wait, say more about that.", "I did not know that at all.",
    "Huh. That is wild.", "Okay, so walk me through it.", "That sounds exhausting, honestly.",
    "Yeah, I can picture that.", "So what happened next?", "Really? How long did that take?",
    "I love that detail.", "Hold on, I want to come back to that.", "That is a great story.",
]

# Ads. 'kind' is informative only; every one of these is paid or a promo and should be skipped.
ADS = {
    'classic': ("sponsor", [
        "This episode is supported by Harbor Quill, the notebook that syncs your handwriting.",
        "Write on paper the way you always have, and your notes show up on every device.",
        "Harbor Quill pages are made from recycled cotton, and the pens never need charging.",
        "Our producer has filled six of them this year alone.",
        "Go to harbor quill dot com slash lantern and use code LANTERN for twenty percent off.",
        "That is harbor quill dot com slash lantern. Now, back to the show.",
    ]),
    'native': ("sponsor", [
        "Okay, I have to tell you about something that has changed my mornings.",
        "For three months I have been sleeping on a Drift Hollow mattress.",
        "It has these little coils that move on their own, so my back does not ache when I wake up.",
        "They give you a hundred nights to try it, and returns are free.",
        "Go to drift hollow dot com slash lantern and you get fifteen percent off your first order.",
        "Again, drift hollow dot com slash lantern.",
    ]),
    'native2': ("sponsor", [
        "Quick thing before we keep going.",
        "I finally switched my phone plan to Ripple Mobile, and my bill dropped by half.",
        "Same towers, same coverage, they just do not run stores, so it costs less.",
        "Setup took me about ten minutes from the couch.",
        "New customers get three months for ten dollars a month at ripple mobile dot com slash lantern.",
    ]),
    'pair_a': ("sponsor", [
        "We are going to take a quick break to thank the folks who make this show possible.",
        "First up, Cobalt Pantry, the meal kit that only uses ingredients from regional farms.",
        "Every box comes with three recipes that take under thirty minutes.",
        "Get your first box free at cobalt pantry dot com with code LANTERN.",
    ]),
    'pair_b': ("sponsor", [
        "This show is also brought to you by Juniper Ledger.",
        "If you run a small business, Juniper Ledger sends your invoices and chases late payments for you.",
        "It connects to your bank and sorts your receipts automatically.",
        "Try it free for sixty days at juniper ledger dot com slash lantern.",
    ]),
    'promo': ("promo", [
        "If you like stories about forgotten places, I think you will love Tidewater Files.",
        "It is a new podcast from Brine Radio about towns that were swallowed by the sea.",
        "Each episode follows one family and what they left behind.",
        "The first season is out now, and you can binge all eight episodes.",
        "Search for Tidewater Files wherever you are listening to this.",
    ]),
    'preroll': ("ad", [
        "Switching car insurance does not have to take an afternoon.",
        "With Pelican Mutual you can get a quote in about two minutes from your phone.",
        "Drivers who switch save an average of four hundred dollars a year.",
        "Pelican Mutual. Insurance that gets out of your way.",
        "Coverage and savings vary. See pelican mutual dot com for details.",
    ]),
    'postroll': ("ad", [
        "Hey, it is Dana from the Lantern Hour team.",
        "If you are thinking about a career change, Northway Academy has online courses in bookkeeping, design and code.",
        "Classes are taught by working professionals and you can learn at night.",
        "Listeners get the first month free at northway academy dot com slash lantern.",
    ]),
    'segue': ("sponsor", [
        "This part of the trip is brought to you by Summit Thread.",
        "Summit Thread makes rain shells that pack down to the size of an orange.",
        "I wore mine the whole way down the river and stayed completely dry.",
        "Use code PADDLE at summit thread dot com for twenty percent off.",
    ]),
    'break_in': ("sponsor", [
        "Hold that thought, because we need to take a short break.",
        "Today's show is sponsored by Orchard Key.",
        "Orchard Key is a password manager for families, so everyone in the house can share logins safely.",
        "It warns you when a password shows up in a data breach.",
        "Try it free at orchard key dot com slash lantern.",
    ]),
    'spot': ("ad", [
        "Gravelline Coffee.",
        "Roasted slowly over two whole days, so your morning does not have to be slow at all.",
        "Gravelline. Look for the blue bag in the freezer aisle.",
    ]),
    'spot2': ("ad", [
        "Tired of tangled cables in every drawer of the house?",
        "The Coilwise organizer keeps every charger and cord in its own little place.",
        "Coilwise. At hardware stores everywhere.",
    ]),
    'chat_ad': ("sponsor", [
        "Sam, you switched to Ripple Mobile last year too, right?",
        "I did, and honestly my bill is about half what it used to be.",
        "Same coverage, same towers, I did not notice any difference except the price.",
        "Okay, so listeners, if you want to try it, go to ripple mobile dot com slash lantern.",
        "First three months are ten dollars a month.",
    ]),
}

# Content that sounds like advertising but is part of the show. Never skip these.
TRAPS = {
    'news': ('News: a company in trouble', [
        "In the news this week, Harbor Quill raised the price of its notebooks for the second time this year.",
        "Customers are angry because the company also removed the free pens from the box.",
        "There were complaints that discount codes from old podcast ads stopped working.",
        "A spokesperson said the codes were never meant to last more than a year.",
        "Honestly, I think they handled it badly, and I said so to their press office.",
    ]),
    'book': ('Guest book announcement', [
        "Before you go, tell people where they can find your work.",
        "My book, The Salt Year, comes out on Tuesday from a small press in Maine.",
        "It is about the year I spent living at the lighthouse museum.",
        "You can find it at any independent bookstore, and I will be reading at the library on Friday.",
        "Thank you so much for having me on.",
    ]),
    'review': ('Kettle review', [
        "We tested three electric kettles this month, and we paid for all of them ourselves.",
        "The cheapest one boiled fastest but the lid started to wobble after a week.",
        "The middle one had the best handle, and it is the one we kept.",
        "None of these companies sent us anything, and there are no discount codes here.",
        "If a review comes with a code, you should ask who is paying for it.",
    ]),
    'adtalk': ('How podcast ads work', [
        "A listener asked how host-read ads actually work, so let me explain.",
        "Usually a company sends the host a list of talking points and a special web address.",
        "The host is supposed to say things like use code SAVE for ten percent off.",
        "The address tells the company how many listeners came from that show.",
        "That is why so many shows end every ad with the same phrase about the show notes.",
        "We do not run ads on this show, which is why we rely on listener donations.",
    ]),
    'oldsponsor': ('Remembering a former sponsor', [
        "Long time listeners will remember that Pelican Mutual sponsored us back in the first season.",
        "They paid for our very first microphone.",
        "They stopped advertising on podcasts years ago, but we still think fondly of them.",
        "Anyway, that is enough nostalgia.",
    ]),
    'mail': ('Listener mail', [
        "Our next letter is from a listener who works in a bike shop.",
        "She says customers keep asking her for discount codes they heard on other podcasts.",
        "She wanted to know whether we would ever do a code for our listeners.",
        "The answer is no, because we do not take sponsors, but thank you for asking.",
    ]),
}

# Harder traps: complete, realistic ads that the show reads as material, not as advertising.
TRICKY_TRAPS = {
    'sketch': ('Sketch: a commercial', [
        "For our sketch this week, Sam wrote a commercial for a product that should not exist.",
        "Are you tired of soup that just sits there in the bowl?",
        "Introducing the Soup Cannon, the only ladle with a spring-loaded launcher.",
        "Serve dinner from across the room, in one smooth motion.",
        "Order in the next ten minutes and get a second Soup Cannon absolutely free.",
        "Use code SPLASH at soup cannon dot com.",
        "Okay, I cannot read that with a straight face.",
        "The part about serving from across the room got me every time we rehearsed.",
    ]),
    'archive': ('A radio commercial from 1958', [
        "This next clip is a radio commercial from nineteen fifty-eight, read by the station announcer.",
        "Friends, is your kitchen as modern as your car?",
        "The new Silverline range cooks a roast in half the time, with a clock that turns the oven off for you.",
        "Visit your Silverline dealer this Saturday and ask about the easy payment plan.",
        "Silverline, the range that thinks ahead.",
        "Notice how that ad runs almost a full minute and never mentions a price.",
        "Ads from that era sold a feeling about the future, not a product.",
    ]),
    'class': ('A student commercial', [
        "In my copywriting class, students had to write a thirty-second spot for a real kind of product.",
        "Here is the one that won, and I am reading it exactly as she wrote it.",
        "Your commute is the best part of your day. You just have not met Larkspur yet.",
        "Larkspur electric bikes fold in three seconds and ride forty miles on a charge.",
        "Book a free test ride at larkspur bikes dot com and use code RIDE for a free helmet.",
        "The class loved that it ended with a clear offer.",
        "I liked that the first line makes a promise and the rest keeps it.",
    ]),
    'quote': ('That ad everyone is running', [
        "Have you heard the ad that is running on every show this month?",
        "It goes, sleep like you mean it, with Drift Hollow, and then the code for fifteen percent off.",
        "What bothers me is the claim that it fixes back pain.",
        "There is no study behind that, and the company would not send me one when I asked.",
        "So that is my rant about mattress ads.",
    ]),
}

PART2 = ["Welcome back to part two, where we answer your questions about everything from part one.",
         "We got more mail than ever this week, so let us go topic by topic."]
FOLLOW = ["A listener wrote in with a question about %s, so let us go over it again.",
          "Several of you asked us to recap %s.", "Going back to %s for a minute.",
          "Here is a follow-up on %s from someone who works in the field."]

INTRO = ["Welcome to The Lantern Hour. I am Avery, and this is my co-host Sam.",
         "Today we have a full show, so let us get right into it."]
OUTRO = ["That is all for this week. Thanks for listening to The Lantern Hour.",
         "We will see you next time. Bye everybody."]

# (id, title, plan, noisy). Plan items: ('intro'|'outro'), ('topic', key), ('ad', key), ('trap', key).
EPISODES = [
    ('long-01', 'Pre-roll, a classic read and two sponsors back to back', False, [
        ('ad', 'preroll'), ('intro',), ('topic', 'bees'), ('ad', 'classic'), ('topic', 'bridges'),
        ('trap', 'news'), ('ad', 'pair_a'), ('ad', 'pair_b'), ('topic', 'lighthouse'), ('outro',)]),
    ('long-02', 'Host reads that never say sponsor', False, [
        ('intro',), ('topic', 'compost'), ('ad', 'native'), ('topic', 'telescope'), ('trap', 'review'),
        ('topic', 'kayak'), ('ad', 'native2'), ('topic', 'typewriter'), ('outro',)]),
    ('long-03', 'A promo for another show and a post-roll', False, [
        ('intro',), ('topic', 'lighthouse'), ('topic', 'chess'), ('ad', 'promo'), ('topic', 'trees'),
        ('trap', 'book'), ('outro',), ('ad', 'postroll')]),
    ('long-04', 'No ads at all, plenty of traps', False, [
        ('intro',), ('trap', 'adtalk'), ('topic', 'pottery'), ('trap', 'news'), ('topic', 'bridges'),
        ('trap', 'oldsponsor'), ('topic', 'bees'), ('trap', 'mail'), ('trap', 'review'), ('outro',)]),
    ('long-05', 'Speech-to-text output with no punctuation', True, [
        ('ad', 'preroll'), ('intro',), ('topic', 'kayak'), ('ad', 'break_in'), ('topic', 'compost'),
        ('trap', 'mail'), ('topic', 'telescope'), ('ad', 'native'), ('topic', 'chess'), ('outro',)]),
    ('long-06', 'A sponsor read that flows straight into the story', False, [
        ('intro',), ('topic', 'trees'), ('ad', 'segue'), ('topic', 'kayak'), ('topic', 'pottery'),
        ('ad', 'break_in'), ('topic', 'typewriter'), ('outro',)]),
    ('long-07', 'The sponsor is also in the news', False, [
        ('intro',), ('topic', 'chess'), ('ad', 'classic'), ('topic', 'bees'), ('topic', 'compost'),
        ('trap', 'news'), ('trap', 'oldsponsor'), ('topic', 'lighthouse'), ('ad', 'native2'), ('outro',)]),
    ('long-08', 'A long episode with four breaks', False, [
        ('ad', 'preroll'), ('intro',), ('topic', 'bridges'), ('topic', 'telescope'), ('ad', 'native'),
        ('topic', 'pottery'), ('topic', 'typewriter'), ('ad', 'promo'), ('topic', 'trees'), ('trap', 'adtalk'),
        ('topic', 'bees'), ('ad', 'pair_a'), ('ad', 'pair_b'), ('topic', 'kayak'), ('topic', 'chess'),
        ('trap', 'book'), ('topic', 'lighthouse'), ('topic', 'compost'), ('ad', 'native2'), ('outro',)]),
    ('long-09', 'A two-part episode about forty minutes long with breaks deep inside', True, [
        ('ad', 'preroll'), ('intro',), ('topic', 'bees'), ('topic', 'bridges'), ('topic', 'lighthouse'),
        ('ad', 'classic'), ('topic', 'compost'), ('topic', 'telescope'), ('trap', 'news'), ('topic', 'kayak'),
        ('topic', 'typewriter'), ('ad', 'promo'), ('topic', 'chess'), ('topic', 'trees'), ('topic', 'pottery'),
        ('trap', 'adtalk'), ('part2',), ('topic2', 'bees'), ('topic2', 'bridges'), ('ad', 'native'),
        ('topic2', 'lighthouse'), ('topic2', 'compost'), ('trap', 'mail'), ('topic2', 'telescope'),
        ('topic2', 'kayak'), ('ad', 'break_in'), ('topic2', 'typewriter'), ('topic2', 'chess'),
        ('topic2', 'trees'), ('topic2', 'pottery'), ('ad', 'segue'), ('outro',), ('ad', 'postroll')]),
    ('long-10', 'A marathon episode over three hours long, read in windows like production', True, None),
]


def marathon():
    """Over three hours: every topic twelve times (alternating the first telling and the recap), traps
    throughout, and an ad break roughly every fifteen minutes, pre- and post-roll included."""
    keys = list(TOPICS)
    ads = ['native', 'classic', 'promo', 'break_in', 'native2', 'segue', 'pair_a', 'chat_ad', 'spot', 'spot2']
    traps = ['news', 'adtalk', 'mail', 'review', 'oldsponsor', 'book']
    plan, n = [('ad', 'preroll'), ('intro',)], 0
    for rnd in range(12):
        for i, key in enumerate(keys):
            plan.append(('topic' if rnd % 2 == 0 else 'topic2', key))
            n += 1
            if n % 9 == 0:
                plan.append(('ad', ads[(n // 9) % len(ads)]))
                if ads[(n // 9) % len(ads)] == 'pair_a':
                    plan.append(('ad', 'pair_b'))
            if n % 7 == 0:
                plan.append(('trap', traps[(n // 7) % len(traps)]))
    return plan + [('outro',), ('ad', 'postroll')]

# Harder episodes: complete fake ads inside the show, short brand spots and ads dropped mid-topic.
TRICKY = [
    ('tricky-01', 'A comedy sketch commercial and one real host read', False, [
        ('intro',), ('topic', 'telescope'), ('trap', 'sketch'), ('topic', 'chess'), ('ad', 'native'),
        ('topic', 'kayak'), ('outro',)]),
    ('tricky-02', 'An old radio commercial and a student ad next to real ones', False, [
        ('intro',), ('topic', 'lighthouse'), ('trap', 'archive'), ('ad', 'classic'), ('topic', 'typewriter'),
        ('trap', 'class'), ('topic', 'trees'), ('ad', 'promo'), ('outro',)]),
    ('tricky-03', 'Short brand spots dropped into the middle of topics', False, [
        ('intro',), ('split', 'bridges', 'spot'), ('topic', 'compost'), ('split', 'pottery', 'spot2'),
        ('topic', 'bees'), ('outro',)]),
    ('tricky-04', 'No ads, four complete fake ones, no punctuation', True, [
        ('intro',), ('trap', 'class'), ('topic', 'kayak'), ('trap', 'sketch'), ('topic', 'telescope'),
        ('trap', 'quote'), ('topic', 'chess'), ('trap', 'archive'), ('outro',)]),
    ('tricky-05', 'A sponsor read as a conversation, next to a rant about another ad', False, [
        ('intro',), ('topic', 'compost'), ('trap', 'quote'), ('topic', 'bees'), ('ad', 'chat_ad'),
        ('split', 'typewriter', 'spot'), ('topic', 'trees'), ('trap', 'sketch'), ('outro',)]),
]

# Typical recognition slips on brand names and web addresses.
MISHEARD = {'harbor quill': 'harbour quil', 'drift hollow': 'drift hollo', 'orchard key': 'orchard ki',
            'pelican mutual': 'pelican mutuel', 'ripple mobile': 'ripple mobil'}


def seconds(text):
    return len(text.split()) / WORDS_PER_SECOND + PAUSE


def noisy(sentences, rng):
    """Lower case, no punctuation, misheard brands, and lines that break mid-sentence like ASR segments."""
    text = ' '.join(sentences).lower()
    for good, bad in MISHEARD.items():
        text = text.replace(good, bad)
    words = re.sub(r"[^a-z0-9' ]", ' ', text).split()
    out = []
    while words:
        n = rng.randint(7, 15)
        out.append(' '.join(words[:n]))
        words = words[n:]
    return out


def build_episode(key, note, rough, plan, rng):
    blocks = []  # (kind, label, sentences)
    for item in plan:
        if item[0] == 'intro':
            blocks.append(('show', None, INTRO))
        elif item[0] == 'outro':
            blocks.append(('show', None, OUTRO))
        elif item[0] == 'topic':
            title, sentences = TOPICS[item[1]]
            mixed = []
            for i, s in enumerate(sentences):
                mixed.append(s)
                if i % 4 == 3 and i < len(sentences) - 1:
                    mixed.append(rng.choice(TALK))
            blocks.append(('show', title, mixed))
        elif item[0] == 'part2':
            blocks.append(('show', 'Part two: listener questions', PART2))
        elif item[0] == 'topic2':
            # Part two revisits each topic in a different order, as a follow-up question and answer.
            title, sentences = TOPICS[item[1]]
            follow = [FOLLOW[len(blocks) % len(FOLLOW)] % title.lower()] + sentences[::-2] + sentences[-2::-2][:4]
            blocks.append(('show', 'Questions: ' + title, follow))
        elif item[0] == 'split':
            # A dynamically inserted ad dropped into the middle of a topic, with no lead-in at all.
            title, sentences = TOPICS[item[1]]
            half = len(sentences) // 2
            blocks.append(('show', title, sentences[:half]))
            blocks.append(('ad', ADS[item[2]][0], ADS[item[2]][1]))
            blocks.append(('show', None, sentences[half:]))
        elif item[0] == 'trap':
            title, sentences = TRAPS.get(item[1]) or TRICKY_TRAPS[item[1]]
            blocks.append(('show', title, sentences))
        else:
            blocks.append(('ad', ADS[item[1]][0], ADS[item[1]][1]))
    lines, expected, topics, t = [], [], [], 0.0
    for kind, label, sentences in blocks:
        start = t
        for text in (noisy(sentences, rng) if rough else sentences):
            lines.append([round(t, 1), text])
            t += seconds(text)
        if kind == 'ad':
            if expected and abs(expected[-1][1] - round(start, 1)) < 0.05:
                expected[-1][1] = round(t, 1)
            else:
                expected.append([round(start, 1), round(t, 1)])
        elif label:
            topics.append(round(start, 1))
    # Ad lines end at the next timestamp, so labels use the same boundaries a detector sees.
    stamps = [l[0] for l in lines] + [round(t, 1)]
    for pair in expected:
        pair[0] = min(stamps, key=lambda s: abs(s - pair[0]))
        pair[1] = min(stamps, key=lambda s: abs(s - pair[1]))
    return dict(id=key, note=note, duration=round(t, 1), lines=lines, expected=expected, topics=topics)


def build(episodes=EPISODES, seed=20261219):
    rng = random.Random(seed)
    return [build_episode(key, note, rough, plan or marathon(), rng) for key, note, rough, plan in episodes]


def build_tricky():
    return build(TRICKY, 20261220)


if __name__ == '__main__':
    stale = []
    for name, cases in (('long_cases.json', build()), ('tricky_cases.json', build_tricky())):
        path = Path(__file__).with_name(name)
        text = json.dumps(cases, indent=1) + '\n'
        if '--check' in sys.argv:
            if not path.exists() or path.read_text() != text:
                stale.append(name)
            continue
        path.write_text(text)
        for case in cases:
            ads = sum(b - a for a, b in case['expected'])
            print(f"{case['id']}: {case['duration'] / 60:.1f} min, {len(case['lines'])} lines, "
                  f"{len(case['expected'])} breaks, {ads:.0f} s of ads")
    if stale:
        sys.exit(' and '.join(stale) + ' out of date')

(() => {
  const main = document.querySelector('.site-main');
  if (!main || !window.gsap || !window.ScrollTrigger) return;
  gsap.registerPlugin(ScrollTrigger);

  // A small animated object answers the page title. Keep the heading still.
  function illustrate(art) {
    const q = gsap.utils.selector(art);
    const tl = gsap.timeline({defaults:{duration:.48,ease:'power2.out'}});
    tl.from(q('.prop'), {scale:.78, rotation:-9, transformOrigin:'50% 80%', ease:'back.out(2)'})
      .from(q('.rays'), {scale:0,transformOrigin:'0% 100%'}, .19);
    switch (art.dataset.art) {
      case 'compass':
        tl.from(q('.needle'), {rotation:-185,transformOrigin:'center', duration:1.1,ease:'elastic.out(1,.54)'},.08);
        break;
      case 'folder': case 'library':
        tl.from(q('.insert'), {y:20,rotation:-15,transformOrigin:'bottom',ease:'back.out(3)'},.14);
        break;
      case 'chat': case 'reply':
        tl.to(q('.dot'), {y:-8,stagger:.09,repeat:1,yoyo:true,duration:.19,ease:'sine.inOut'},.12);
        break;
      case 'mail': case 'send':
        tl.from(q('.flap'), {scaleY:-.55, transformOrigin:'top'},.04)
          .from(q('.stamp'), {scale:0, transformOrigin:'center',ease:'back.out(3)'},.32);
        break;
      case 'bell':
        tl.from(q('.prop'), {rotation:30,transformOrigin:'50% 0%',ease:'elastic.out(1,.26)',duration:1.15},.32);
        break;
      case 'activity': case 'chart':
        tl.from(q('.bar'), {scaleY:.15,transformOrigin:'bottom',stagger:.1},.08);
        break;
      case 'control':
        tl.from(q('.slider'), {x:i=>i ? -23 : 23,stagger:.08},.12);
        break;
      case 'studio': case 'pencil':
        tl.from(q('.scribble'), {strokeDasharray:100,strokeDashoffset:100,duration:.65},.12)
          .from(q('.pen'), {x:28,y:-6,rotation:14,transformOrigin:'bottom left',duration:.65},.12);
        break;
      default:
        tl.from(q('.face'), {scaleY:.05, transformOrigin:'center',duration:.18},.26);
    }
    return tl;
  }

  gsap.matchMedia().add('(prefers-reduced-motion: no-preference)', () => {
    let removeGesture;
    const art = main.querySelector('.page-art');
    if (art) {
      const intro = illustrate(art);
      // On a second visit to the heading the reader can replay its gesture.
      const replay = () => { if (!intro.isActive()) intro.restart(); };
      art.addEventListener('pointerenter', replay);
      art.addEventListener('touchstart', replay, {passive:true});
      removeGesture = () => {
        art.removeEventListener('pointerenter', replay);
        art.removeEventListener('touchstart', replay);
      };
    }
    const hero = main.querySelector('.opening');
    if (hero) {
      gsap.timeline({scrollTrigger:{trigger:hero,start:'top top',end:'bottom top',scrub:.35}})
        .to('.lens',{rotation:12,svgOrigin:'360 236',ease:'none'},0)
        .to('.glints',{y:-24,scale:.85,transformOrigin:'center',ease:'none'},0);
    }

    // Animate on entry only. Sections remain readable even before a trigger fires.
    function enter(selector, from, group = 4) {
      const nodes = main.querySelectorAll(selector);
      if (!nodes.length) return;
      ScrollTrigger.batch(nodes, {
        start:'clamp(top 97%)',once:true,interval:.04,batchMax:group,
        onEnter(batch) {
          const targets = batch.filter(el => !el.matches(':focus-within,:target'));
          if (targets.length) gsap.from(targets, {
            duration:.36, ease:'power3.out', stagger:.045, ...from, clearProps:'transform,opacity,transformOrigin'
          });
        }
      });
    }
    enter('.peek,.profile-avatar,.product-title img,.recovery span', {rotation:-14,scale:.8,ease:'back.out(2)'});
    enter('.sampler > div:first-child,.home-section-heading h2,.test-prompt', {x:-14,opacity:.45});
    enter('.test-sheet,.testing-request,.feedback-note,.listing-sample', {rotation:-1.4,y:12,scale:.97,ease:'back.out(1.6)'});
    enter('.category-index li a,.category-shortlist li a', {x:-16,opacity:.4},6);
    enter('.board-column,.report-highlights > div', {scale:.95,y:14,transformOrigin:'bottom',ease:'back.out(1.7)'});
    enter('.product-thumbnail,.sender-letter,.shelf-person .account-initial', {rotation:-25,scale:.72,ease:'back.out(2.2)'});
    enter('.product-cover,.product-gallery img', {scale:.96,opacity:.55,duration:.65});
    enter('.product-report dd,.ledger-totals dd,.need-count', {y:9,opacity:.4});
    enter('.community-message,.community-thread,.home-problem,.sample-need blockquote', {
      x:(_,el)=>el.classList.contains('from-you') ? 9 : -9,scale:.97,opacity:.55
    });
    enter('.activity-log time,.activity-log section h2,.personal-record summary,.need-row h2', {x:-10,opacity:.5});
    enter('.response-scale label span', {scale:.78,transformOrigin:'center',ease:'back.out(2)'},5);
    enter('.feedback-progress span:first-child', {scaleX:0,transformOrigin:'left'});
    enter('.editor-section legend,.product-overview h2,.personal-feed h2,.profile-sections h2,.need-layout h2,.form-fields legend', {opacity:.5,y:9});

    enter('.product-actions h2,.social-empty h2', {y:5,opacity:.7});
    enter('.tabs a[aria-current],.collection-nav a[aria-current],.personal-nav a[aria-current],.step-list [aria-current]', {scale:.94,ease:'back.out(2)'});

    // The editor follows the current chapter without taking focus from a field.
    const links = [...main.querySelectorAll('.editor-nav a[href^="#"]')];
    links.forEach(link => {
      const section = document.getElementById(link.hash.slice(1));
      if (!section) return;
      const select = () => {
        links.forEach(other => other.removeAttribute('aria-current'));
        link.setAttribute('aria-current','location');
      };
      ScrollTrigger.create({
        trigger:section, start:'top 38%', end:'bottom 38%', onEnter:select, onEnterBack:select
      });
    });

    // Reveal the shape of the data, keeping actual totals available at all times.
    main.querySelectorAll('.product-report .list-row dl').forEach(group => {
      const terms = group.querySelectorAll('dt');
      if (terms.length) gsap.from(terms, {x:-9, opacity:.55, duration:.42, stagger:.05,
        clearProps:'transform,opacity', scrollTrigger:{trigger:group,start:'clamp(top 94%)',once:true}});
    });
    enter('.product-overview .prose li,.discussion-page .panel > p,.need-layout .stack > div > p', {opacity:.6,y:7});

    enter('.product-actions .actions:first-of-type > *,.personal-record .list-row h3,.shelf-person h2', {opacity:.6,y:7});
    enter('.access .page-heading p,.recovery p,.narrow .page-heading p', {opacity:.55,y:6});

    // Draw the section marker as the reader moves down a long page.
    const sections = main.querySelectorAll('.editor-section legend, .home-section-heading h2, .personal-feed .section-head h2, .product-results h2, .need-section header h2');
    sections.forEach(heading => {
      heading.classList.add('section-marker');
      gsap.fromTo(heading, {'--mark':0}, {'--mark':1,ease:'none',
        scrollTrigger:{trigger:heading,start:'clamp(top 98%)',end:'clamp(top 71%)',scrub:.3}
      });
    });
    const bar = document.createElement('div');
    bar.className = 'scroll-meter';
    bar.setAttribute('aria-hidden','true');
    document.body.append(bar);
    gsap.fromTo(bar,{scaleX:0},{scaleX:1,ease:'none',scrollTrigger:{start:0,end:'max',scrub:true,
      onRefresh:()=>{bar.hidden=ScrollTrigger.maxScroll(window)<40}
    }});
    let refreshFrame;
    const refresh = () => {
      cancelAnimationFrame(refreshFrame);
      refreshFrame = requestAnimationFrame(() => ScrollTrigger.refresh());
    };
    const resize = new ResizeObserver(refresh);
    resize.observe(main);
    return () => {
      removeGesture?.();
      resize.disconnect();
      cancelAnimationFrame(refreshFrame);
      bar.remove();
      sections.forEach(heading=>heading.classList.remove('section-marker'));
    };
  });
})();
